"""Build the distillation string set (neural/distil/README.md, step 1 and 2).

Reads only local files: the terrain file's meaning_vector strings, the WaniKani API cache
(sources/wanikani-api/subjects.json), JMdict (sources/jmdict-eng-*.json.zip), and a sink
snapshot (accepted-answer snapshots and typed meaning answers in `events`; the label check's
685 wrong answers in `wrong_answer` / `trial_wrong`). Writes, into a git-ignored folder:

  strings.jsonl   one row per unique normalised string: text, source, sources, split, base
  build.json      counts and the parameters used

Everything written is derived from WaniKani and from Dave's answers: private, never committed.
With `--jmdict-only` it reads JMdict and nothing else, so none of that applies.

    python3 neural/distil/build.py --terrain dist/terrain-v1-d4fadf3eea74.sqlite \
        --sink ../practice-sink/data/sink-20261120T044313Z.sqlite --out dist/distil
    python3 neural/distil/build.py --terrain dist/terrain-v1-d4fadf3eea74.sqlite   # no sink
    python3 neural/distil/build.py --jmdict-only --no-typos --out dist/distil-jmdict
"""

import argparse
import collections
import glob
import hashlib
import json
import random
import re
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from terrain.text import normalize_meaning  # noqa: E402

SEED = 20261122
CONFIG = "qwen3-embedding-0.6b-instruct"
# The source that names a string when several supply it (strongest first). A misspelling is
# only ever a misspelling: if it is also a real string, the real source wins.
PRIORITY = ["terrain", "wanikani", "sink", "jmdict", "typo"]
TEST_SHARE = 0.02
# JMdict glosses: plain glosses only (as the benchmark), and short enough to be a typed answer.
JMDICT_MAX_WORDS = 6
JMDICT_MAX_CHARS = 48
# Misspellings: about a third of the final set, so half as many as the real strings.
TYPO_SHARE = 1 / 3
TYPO_MIN_LETTERS = 4

QWERTY = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]


def neighbours():
    pos = {c: (r, i) for r, row in enumerate(QWERTY) for i, c in enumerate(row)}
    near = {}
    for c, (r, i) in pos.items():
        near[c] = [d for d, (r2, i2) in pos.items()
                   if d != c and abs(r2 - r) <= 1 and abs(i2 - i + (r2 - r) * 0.5) <= 1]
    return near


NEAR_KEYS = neighbours()


def usable(s):
    """A string the phone could send: some Latin letter or digit, no Japanese, nothing
    unprintable. Applied to JMdict and typed answers only: every WaniKani meaning is kept."""
    if not s or len(s) > 80 or not re.search(r"[a-z0-9]", s):
        return False
    if re.search(r"[　-鿿＀-￯]", s):
        return False
    return all(c.isprintable() for c in s)


def loose(s):
    """The holdout key: letters and digits only, so no spacing, punctuation or case variant of
    a held-out answer can slip into training."""
    return re.sub(r"[^a-z0-9]", "", normalize_meaning(s))


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def terrain_strings(path):
    db = ro(path)
    return [t for (t,) in db.execute(
        "SELECT text FROM meaning_vector WHERE model = ? ORDER BY text", (CONFIG,))]


def wanikani_strings(api_dir, sink):
    out = set()
    subjects = json.loads((Path(api_dir) / "subjects.json").read_text())["subjects"]
    for s in subjects.values():
        for m in s["data"]["meanings"]:
            out.add(normalize_meaning(m["meaning"]))
        for m in s["data"].get("auxiliary_meanings") or []:
            out.add(normalize_meaning(m["meaning"]))
    if sink is None:
        return out
    # The accepted answers each trial carried (meanings, Dave's own synonyms, the blacklist).
    for (line,) in ro(sink).execute(
            "SELECT line FROM events WHERE kind = 'trial' "
            "AND json_extract(line, '$.link') = 'meaning'"):
        snap = json.loads(line).get("accepted_answers_snapshot") or {}
        for key in ("meanings", "synonyms", "blacklist"):
            for m in snap.get(key) or []:
                out.add(normalize_meaning(m))
    return out


def holdout_answers(sink):
    """The label check's 685 wrong meaning answers (practice-sink labels, port test): both
    tables, each attempt once, as ~/tmp/qwen3-port-test/scripts/common.py reads them. None
    without a sink: there is then no label check to hold answers out for."""
    if sink is None:
        return []
    rows = ro(sink).execute(
        "SELECT attempt_id, subject_id, text FROM trial_wrong WHERE link = 'meaning' "
        "UNION SELECT attempt_id, subject_id, text FROM wrong_answer WHERE axis = 'meaning' "
        "ORDER BY attempt_id").fetchall()
    seen, out = set(), []
    for a, _, t in rows:
        if a not in seen:
            seen.add(a)
            out.append(t)
    return out


def sink_typed(sink):
    """Every typed meaning answer in the snapshot's trial events, right or wrong."""
    out = collections.Counter()
    if sink is None:
        return out
    for (line,) in ro(sink).execute(
            "SELECT line FROM events WHERE kind = 'trial' AND producer = 'tsurukame' "
            "AND json_extract(line, '$.link') = 'meaning'"):
        e = json.loads(line)
        if e.get("submitted_text") is not None:
            out[normalize_meaning(e["submitted_text"])] += 1
    return out


def jmdict_strings(path):
    data = json.load(zipfile.ZipFile(path).open(Path(path).name.split("+")[0] + ".json"))
    out = set()
    for entry in data["words"]:
        for sense in entry["sense"]:
            for g in sense["gloss"]:
                if g.get("lang", "eng") != "eng" or g.get("type") is not None:
                    continue
                n = normalize_meaning(g["text"])
                if len(n.split()) <= JMDICT_MAX_WORDS and len(n) <= JMDICT_MAX_CHARS:
                    out.add(n)
    return out, data.get("version"), data.get("dictDate")


def one_edit(s, rng):
    """One plausible typing slip inside a word: swap two neighbours, drop a letter, double a
    letter, hit a neighbouring key instead, or hit it as well."""
    idx = [i for i, c in enumerate(s) if c.isalpha()]
    if len(idx) < 2:
        return s, None
    kind = rng.choice(["swap", "drop", "double", "near", "insert"])
    i = rng.choice(idx)
    if kind == "swap":
        pairs = [j for j in idx if j + 1 < len(s) and s[j + 1].isalpha() and s[j] != s[j + 1]]
        if not pairs:
            return s, None
        j = rng.choice(pairs)
        return s[:j] + s[j + 1] + s[j] + s[j + 2:], kind
    if kind == "drop":
        return s[:i] + s[i + 1:], kind
    if kind == "double":
        return s[:i] + s[i] + s[i:], kind
    keys = NEAR_KEYS.get(s[i])
    if not keys:
        return s, None
    k = rng.choice(keys)
    if kind == "near":
        return s[:i] + k + s[i + 1:], kind
    j = i + rng.randint(0, 1)  # the extra key just before or just after the intended one
    return s[:j] + k + s[j:], kind


def misspell(s, edits, rng, tries=8):
    for _ in range(tries):
        t, kinds = s, []
        for _ in range(edits):
            t, kind = one_edit(t, rng)
            if kind is None:
                break
            kinds.append(kind)
        if len(kinds) == edits and t != s and t.strip() == t and "  " not in t:
            return t, kinds
    return None, None


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--terrain", help="the terrain file (needed unless --jmdict-only)")
    p.add_argument("--sink", help="a practice-sink snapshot; without one there are no typed "
                                  "answers and nothing is held out for the label check")
    p.add_argument("--jmdict-only", action="store_true",
                   help="JMdict's glosses alone: no terrain, WaniKani cache or sink is read")
    p.add_argument("--no-typos", action="store_true",
                   help="make no misspellings (every shipped student leaves them out)")
    p.add_argument("--api", default=str(REPO / "sources/wanikani-api"))
    p.add_argument("--jmdict", default=None)
    p.add_argument("--out", default=str(REPO / "dist/distil"))
    a = p.parse_args(argv)
    if a.jmdict_only and (a.terrain or a.sink):
        p.error("--jmdict-only reads neither --terrain nor --sink")
    if not a.jmdict_only and not a.terrain:
        p.error("--terrain is needed (or --jmdict-only)")

    out = Path(a.out)
    ignored = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q",
                              str(out / "strings.jsonl")]).returncode == 0
    if not ignored:
        raise SystemExit(f"{out} is not git-ignored: refusing to write WaniKani-derived data there")
    out.mkdir(parents=True, exist_ok=True)
    jmdict_path = a.jmdict or sorted(glob.glob(str(REPO / "sources/jmdict-eng-*.json.zip")))[-1]

    rng = random.Random(SEED)
    sources = collections.defaultdict(set)   # text -> {source}
    raw = collections.Counter()
    if not a.jmdict_only:
        for t in terrain_strings(a.terrain):
            sources[t].add("terrain"); raw["terrain"] += 1
        for t in wanikani_strings(a.api, a.sink):
            sources[t].add("wanikani"); raw["wanikani"] += 1
    typed = sink_typed(a.sink)
    for t in typed:
        sources[t].add("sink"); raw["sink"] += 1
    jm, jm_version, jm_date = jmdict_strings(jmdict_path)
    for t in jm:
        sources[t].add("jmdict"); raw["jmdict"] += 1

    dropped_unusable = collections.Counter()
    for t in list(sources):
        if not sources[t] & {"terrain", "wanikani"} and not usable(t):
            for s in sources.pop(t):
                dropped_unusable[s] += 1

    held = holdout_answers(a.sink)
    held_keys = {loose(t) for t in held} - {""}
    held_norm = sorted({normalize_meaning(t) for t in held})

    def primary(srcs):
        return next(s for s in PRIORITY if s in srcs)

    rows = {}
    for t, srcs in sources.items():
        rows[t] = {"text": t, "source": primary(srcs), "sources": sorted(srcs, key=PRIORITY.index),
                   "base": None}
    # The held-out answers themselves are embedded too (split "holdout"), for evaluation only.
    for t in held_norm:
        if usable(t) and t not in rows:
            rows[t] = {"text": t, "source": "holdout", "sources": ["holdout"], "base": None}

    # Misspellings: three of every WaniKani-side string (terrain, wanikani, sink), then one of a
    # random draw of JMdict glosses, up to a third of the set.
    real = [t for t in sorted(rows) if loose(t) not in held_keys]
    budget = 0 if a.no_typos else int(len(real) * TYPO_SHARE / (1 - TYPO_SHARE))
    wk_side = [t for t in real if rows[t]["source"] in ("terrain", "wanikani", "sink")]
    jm_side = [t for t in real if rows[t]["source"] == "jmdict"]
    rng.shuffle(jm_side)
    typo_kinds = collections.Counter()
    typo_dropped = collections.Counter()
    made = 0

    def add_typos(base, plan):
        nonlocal made
        if sum(c.isalpha() for c in base) < TYPO_MIN_LETTERS:
            return
        for edits in plan:
            if made >= budget:
                return
            t, kinds = misspell(base, edits, rng)
            if t is None:
                typo_dropped["no_edit"] += 1
                continue
            if t in rows:
                typo_dropped["collides_with_existing"] += 1
                continue
            if loose(t) in held_keys:
                typo_dropped["matches_holdout"] += 1
                continue
            rows[t] = {"text": t, "source": "typo", "sources": ["typo"], "base": base,
                       "edits": kinds}
            typo_kinds[f"{edits}:" + "+".join(sorted(kinds))] += 1
            made += 1

    for base in wk_side:
        add_typos(base, (1, 1, 2))
    for base in jm_side:
        if made >= budget:
            break
        add_typos(base, (1,) if rng.random() < 0.7 else (2,))

    # Splits. Holdout: anything whose loose form is a held-out answer. Test: 2% of each real
    # source, seeded; a misspelling follows its base string, so no test string's typo trains.
    split = {}
    moved_to_holdout = collections.Counter()
    for t, r in rows.items():
        if loose(t) in held_keys:
            split[t] = "holdout"
            if r["source"] != "holdout":
                moved_to_holdout[r["source"]] += 1
    by_source = collections.defaultdict(list)
    for t in sorted(rows):
        if t not in split and rows[t]["source"] != "typo":
            by_source[rows[t]["source"]].append(t)
    split_rng = random.Random(SEED + 1)
    for src, texts in by_source.items():
        n_test = round(len(texts) * TEST_SHARE)
        test = set(split_rng.sample(texts, n_test))
        for t in texts:
            split[t] = "test" if t in test else "train"
    for t, r in rows.items():
        if t not in split:
            split[t] = split.get(r["base"], "train")
    for t in rows:
        rows[t]["split"] = split[t]

    # The holdout guarantee, checked rather than assumed.
    leaks = [t for t, r in rows.items() if r["split"] != "holdout" and loose(t) in held_keys]
    assert not leaks, leaks[:10]

    ordered = sorted(rows.values(), key=lambda r: r["text"])
    with open(out / "strings.jsonl", "w", encoding="utf-8") as f:
        for r in ordered:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    counts = collections.Counter((r["source"], r["split"]) for r in ordered)
    by_src = collections.defaultdict(dict)
    for (s, sp), n in sorted(counts.items()):
        by_src[s][sp] = n
    digest = hashlib.sha256((out / "strings.jsonl").read_bytes()).hexdigest()
    summary = {
        "strings": len(ordered),
        "sha256": digest,
        "by_source_and_split": by_src,
        "by_split": dict(collections.Counter(r["split"] for r in ordered)),
        "raw_before_dedup": dict(raw),
        "dropped_unusable": dict(dropped_unusable),
        "holdout": {"answers": len(held), "distinct_normalised": len(held_norm),
                    "loose_keys": len(held_keys),
                    "real_strings_moved_to_holdout": dict(moved_to_holdout)},
        "typos": {"budget": budget, "made": made, "kinds": dict(typo_kinds.most_common()),
                  "dropped": dict(typo_dropped)},
        "sink_typed_distinct": len(typed),
        "params": {"seed": SEED, "configuration": CONFIG, "test_share": TEST_SHARE,
                   "jmdict": Path(jmdict_path).name, "jmdict_version": jm_version,
                   "jmdict_date": jm_date, "jmdict_max_words": JMDICT_MAX_WORDS,
                   "jmdict_max_chars": JMDICT_MAX_CHARS, "typo_share": 0 if a.no_typos else TYPO_SHARE,
                   "terrain": a.terrain and Path(a.terrain).name,
                   "sink": a.sink and Path(a.sink).name,
                   "priority": PRIORITY},
    }
    (out / "build.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
