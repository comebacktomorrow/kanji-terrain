"""Does correcting a typed answer's spelling before the model embeds it help the labels?
(neural/distil/README.md, "Spelling correction").

Two correctors:
- `domain`: a word list with frequencies, built from the words of the real strings (terrain
  meanings, WaniKani meanings, JMdict glosses; not the generated misspellings or the typed
  answers). A word of the answer that is in the list is left alone. Any other is replaced by the
  most frequent list word one edit away, else two (an edit: delete, insert or substitute a
  letter, or swap two adjacent letters), ties by frequency then alphabetically; if there is
  none it is left alone. Deterministic and simple enough to write identically in Swift.
- `snap` (scored as its own variant): the whole answer snapped to the learnt items' English it
  most likely meant, within the answer checker's typo tolerance (labels.py's `tolerance` and
  `osa`), and that English's stored teacher vector used instead of the model; answers that
  snap to nothing are embedded as typed.
- `apple`: macOS NSSpellChecker (iOS UITextChecker's counterpart), English, first guess for
  each word it flags (applespell.swift).

labels.py's own rules (exact matches, the checker's typo tolerance) always see the raw answer,
as on the sink; the corrector only changes the text the model embeds. Each embedder is scored
three ways against the reference (the terrain pipeline on the raw answer, which is what the sink
serves today): `raw`; `corrected` (always embed the corrected text); and `when_unknown` (embed
the corrected text only if the raw answer has a word outside the domain list). For the domain
corrector `corrected` and `when_unknown` are the same by construction. The teacher (the
terrain pipeline) is also run on corrected text, to see what correction would change in the
sink's own labels.

    neural/.venv/bin/python neural/distil/corrector.py dist/distil/runs/bge-small/epoch-5 ...
"""

import argparse
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
import eval as E  # noqa: E402

WORD = re.compile(r"[a-z]+")
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def word_list(data):
    freq = collections.Counter()
    for line in (data / "strings.jsonl").read_text().splitlines():
        r = json.loads(line)
        if set(r["sources"]) & {"terrain", "wanikani", "jmdict"}:
            freq.update(WORD.findall(r["text"]))
    return freq


def edits1(w):
    splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
    out = set()
    for a, b in splits:
        if b:
            out.add(a + b[1:])
            for c in LETTERS:
                out.add(a + c + b[1:])
        if len(b) > 1:
            out.add(a + b[1] + b[0] + b[2:])
        for c in LETTERS:
            out.add(a + c + b)
    out.discard(w)
    return out


QWERTY = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
_POS = {c: (r, i) for r, row in enumerate(QWERTY) for i, c in enumerate(row)}


def neighbours(x, y):
    """Neighbouring keys on a QWERTY keyboard (rows offset by half a key)."""
    if x not in _POS or y not in _POS or x == y:
        return False
    (r1, i1), (r2, i2) = _POS[x], _POS[y]
    return abs(r2 - r1) <= 1 and abs(i2 - i1 + (r2 - r1) * 0.5) <= 1


def weighted_osa(intended, typed):
    """Optimal string alignment where swapping two adjacent letters, or hitting a neighbouring
    key instead, costs 0.5 and every other edit 1. Returns (cost, edits) with each edit tagged:
    swap, neighbouring key, dropped letter, extra letter, other."""
    a, b = intended, typed
    n, m = len(a), len(b)
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = float(i)
    for j in range(m + 1):
        d[0][j] = float(j)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sub = 0.0 if a[i - 1] == b[j - 1] else (0.5 if neighbours(a[i - 1], b[j - 1]) else 1.0)
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + sub)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1] \
                    and a[i - 1] != a[i - 2]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 0.5)
    edits, i, j = [], n, m
    while i > 0 or j > 0:
        if (i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
                and a[i - 1] != a[i - 2] and d[i][j] == d[i - 2][j - 2] + 0.5):
            edits.append("swap"); i -= 2; j -= 2; continue
        if i > 0 and j > 0:
            sub = 0.0 if a[i - 1] == b[j - 1] else (0.5 if neighbours(a[i - 1], b[j - 1]) else 1.0)
            if d[i][j] == d[i - 1][j - 1] + sub:
                if sub:
                    edits.append("neighbouring key" if sub == 0.5 else "other")
                i -= 1; j -= 1; continue
        if j > 0 and d[i][j] == d[i][j - 1] + 1:
            edits.append("extra letter"); j -= 1; continue
        edits.append("dropped letter"); i -= 1
    return d[n][m], edits[::-1]


class Domain:
    def __init__(self, freq):
        self.freq = freq

    def best(self, cands):
        known = [c for c in cands if c in self.freq]
        return min(known, key=lambda c: (-self.freq[c], c)) if known else None

    def word(self, w):
        if w in self.freq:
            return w
        e1 = edits1(w)
        b = self.best(e1)
        if b:
            return b
        b = self.best({e2 for e in e1 for e2 in edits1(e)})
        return b or w

    def __call__(self, text):
        return WORD.sub(lambda m: self.word(m.group(0)), text)

    def unknown(self, text):
        return any(w not in self.freq for w in WORD.findall(text))


def apple(texts):
    out = subprocess.run(["swift", str(HERE / "applespell.swift")], input="\n".join(texts) + "\n",
                         capture_output=True, text=True, check=True).stdout
    fixed = json.loads(out)
    assert len(fixed) == len(texts)
    return dict(zip(texts, fixed))


def key(lab):
    return None if lab is None else (lab["text"], lab["class"], lab.get("subject"))


def labels(L, terrain, vectors, ans, learnt):
    """`vectors`: typed text -> vector, or (subject, typed text) -> vector."""
    out = []
    for _, s, t in ans:
        n = L.normalize_meaning(t)
        v = vectors.get((s, n), vectors.get(n))
        out.append(L.label(terrain, E.Fixed({n: v}), s, t, learnt))
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("students", nargs="*")
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    p.add_argument("--terrain", default=str(REPO / "dist/terrain-v1-d4fadf3eea74.sqlite"))
    p.add_argument("--sink", default=str(REPO.parent / "practice-sink/data/sink-20261120T044313Z.sqlite"))
    p.add_argument("--labels", default=str(REPO.parent / "practice-sink/embedder/labels.py"))
    p.add_argument("--out", default=str(REPO / "dist/distil/corrector.json"))
    a = p.parse_args(argv)
    data = Path(a.data)

    L = E.load_labels(a.labels)
    terrain = L.Terrain(a.terrain)
    ans = E.answers(a.sink)
    learnt = {s for (s,) in E.ro(a.sink).execute("SELECT subject_id FROM learnt_ref")}
    typed = sorted({L.normalize_meaning(t) for _, _, t in ans})
    typed = [t for t in typed if len(t) >= 2]

    freq = word_list(data)
    dom = Domain(freq)
    fixes = {"domain": {t: dom(t) for t in typed}, "apple": apple(typed)}
    unknown = {t: dom.unknown(t) for t in typed}
    # `snap`: the typed answer as a whole snapped to the learnt items' English it most likely
    # meant: fewest edits within the checker's tolerance for that English (labels.py's
    # `tolerance` and `osa`), then the item most closely related to the asked one (labels.py's
    # RELATION_ORDER; the asked item itself first), then the lowest subject id, as labels.py's
    # own typo rule picks. That English's stored vector is used: no model for those.
    learnt_english = sorted(n for n, owners in terrain.owners.items()
                            if any(o in learnt for o, _ in owners))
    near = {}
    for t in typed:
        c = []
        for n in learnt_english:
            tol = L.tolerance(n)
            if tol == 0 or abs(len(n) - len(t)) > tol:
                continue
            d = L.osa(t, n)
            if d <= tol:
                c.append((d, n))
        near[t] = c

    def snap(subj, t, ranked=False):
        best = None
        for d, n in near.get(t, []):
            if ranked:  # same candidates (WaniKani's tolerance), ranked by weighted edits
                d = weighted_osa(n, t)[0]
            for o, _ in terrain.owners[n]:
                if o not in learnt and o != subj:
                    continue
                close = -1 if o == subj else terrain.related.get(
                    (min(o, subj), max(o, subj)), len(L.RELATION_ORDER))
                cand = (d, close, o, n)
                if best is None or cand < best:
                    best = cand
        return best[3] if best else t

    pairs = sorted({(subj, L.normalize_meaning(t)) for _, subj, t in ans
                    if len(L.normalize_meaning(t)) >= 2})
    snapped = {(subj, t): snap(subj, t) for subj, t in pairs}
    # `snap_unknown`: snap only an answer with a word outside the domain word list (a likely
    # typo); a correctly spelled phrase ("to present", "a wish") goes to the model as typed.
    snapped_unknown = {(subj, t): (v if dom.unknown(t) else t) for (subj, t), v in snapped.items()}
    # `snap_unknown_ranked`: the same snaps allowed, candidates ranked by a weighted edit
    # distance (adjacent swap and neighbouring key 0.5, all else 1), then labels.py's order.
    snapped_ranked = {(subj, t): (snap(subj, t, ranked=True) if dom.unknown(t) else t)
                      for subj, t in pairs}
    SNAPS = {"snap": snapped, "snap_unknown": snapped_unknown,
             "snap_unknown_ranked": snapped_ranked}
    variants = {"raw": {t: t for t in typed}, **SNAPS}
    for name, fx in fixes.items():
        variants[f"{name}_corrected"] = fx
        variants[f"{name}_when_unknown"] = {t: (fx[t] if unknown[t] else t) for t in typed}

    # Answers whose typed text the model actually sees (labels.py as served).
    probe = E.Fixed({t: np.zeros(1024, dtype=np.float32) for t in typed})
    through = set()
    for _, s, t in ans:
        before = probe.calls
        try:
            L.label(terrain, probe, s, t, learnt)
        except Exception:
            pass
        if probe.calls > before:
            through.add(L.normalize_meaning(t))

    report = {"word_list": {"words": len(freq), "occurrences": sum(freq.values())},
              "typed_distinct": len(typed), "typed_reaching_model": len(through),
              "learnt_english": len(learnt_english),
              "changed": {n: sum(fx[t] != t for t in typed) for n, fx in fixes.items()},
              "changed_reaching_model": {n: sum(fx[t] != t for t in through)
                                         for n, fx in fixes.items()},
              "corrections": {n: {t: fx[t] for t in typed if fx[t] != t and t in through}
                              for n, fx in fixes.items()},
              "correctors_differ": [{"typed": t, "domain": fixes["domain"][t],
                                     "apple": fixes["apple"][t]} for t in sorted(through)
                                    if fixes["domain"][t] != fixes["apple"][t]],
              "results": {}}

    # Reference: the terrain pipeline on the raw text (what the sink serves).
    from neural.embedder import Embedder as Terrain
    teacher = Terrain(E.CONFIG)
    cache = {}

    def tvec(text):
        if text not in cache:
            cache[text] = teacher.embed(text)
        return cache[text]

    ref_labels = labels(L, terrain, {t: tvec(t) for t in typed}, ans, learnt)

    # What the snap means without any student, and where it skips labels.py's cosine guard on
    # a typo match (the typed vector becomes the snapped word's own, so the guard always passes).
    for sname, smap in SNAPS.items():
        deferred, skipped_guard = [], []
        for _, subj, t in ans:
            n = L.normalize_meaning(t)
            if n not in through:
                continue
            if smap[(subj, n)] == n:
                deferred.append(n)
                continue
            v = tvec(n)
            asked = terrain.meanings.get(subj) or []
            own = max(float(v @ terrain.vectors[m]) for _, m in asked)
            to_snap = float(v @ terrain.vectors[smap[(subj, n)]])
            if to_snap < own:
                skipped_guard.append({"subject": subj, "characters": terrain.characters.get(subj),
                                      "typed": n, "snapped_to": smap[(subj, n)],
                                      "teacher_cos_to_snapped": round(to_snap, 4),
                                      "teacher_cos_to_asked": round(own, 4)})
        report[sname] = {"answers_reaching_model": sum(L.normalize_meaning(t) in through
                                                        for _, _, t in ans),
                         "snapped": sorted({(t, v, terrain.characters.get(subj))
                                            for (subj, t), v in smap.items()
                                            if t in through and v != t}),
                         "deferred_without_student": len(deferred),
                         "deferred_distinct": len(set(deferred)),
                         "guard_would_have_refused": skipped_guard}

    changes = []
    for (subj, t), v in sorted(snapped_unknown.items()):
        if t in through and snapped_ranked[(subj, t)] != v:
            changes.append({"subject": subj, "characters": terrain.characters.get(subj),
                            "typed": t, "before": v, "after": snapped_ranked[(subj, t)],
                            "cost_before": weighted_osa(v, t)[0],
                            "cost_after": weighted_osa(snapped_ranked[(subj, t)], t)[0]})
    kinds, combos, per_answer = collections.Counter(), collections.Counter(), []
    for _, subj, t in ans:
        n = L.normalize_meaning(t)
        if n not in through or snapped_unknown.get((subj, n), n) == n:
            continue
        target = snapped_unknown[(subj, n)]
        edits = weighted_osa(target, n)[1]
        kinds.update(edits)
        combos[" + ".join(sorted(edits))] += 1
        per_answer.append({"typed": n, "snapped_to": target, "edits": edits})
    report["ranking"] = {"changed_targets": changes, "edit_types_per_edit": dict(kinds.most_common()),
                         "edit_types_per_answer": dict(combos.most_common()),
                         "snapped_answers": len(per_answer), "tagged": per_answer}

    embedders = [("teacher", tvec)]
    for sdir in a.students:
        s = E.load_embedder(sdir, "cpu")
        embedders.append((Path(sdir).parent.name + "/" + Path(sdir).name, s.embed))

    for name, fn in embedders:
        res = {}
        raw_labels = None
        for vname, mapping in variants.items():
            if vname in SNAPS:
                vecs = {(subj, t): (terrain.vectors[v] if v != t else fn(t))
                        for (subj, t), v in mapping.items()}
            else:
                vecs = {t: fn(mapping[t]) for t in typed}
            got = labels(L, terrain, vecs, ans, learnt)
            if vname == "raw":
                raw_labels = got
            agree = sum(key(x) == key(y) for x, y in zip(ref_labels, got))
            model_ans = [i for i, (_, _, t) in enumerate(ans) if L.normalize_meaning(t) in through]
            agree_model = sum(key(ref_labels[i]) == key(got[i]) for i in model_ans)
            worse, better = [], []
            for i, (_, subj, t) in enumerate(ans):
                r, b0, b1 = key(ref_labels[i]), key(raw_labels[i]), key(got[i])
                n = L.normalize_meaning(t)
                case = {"subject": subj, "characters": terrain.characters.get(subj), "typed": n,
                        "embedded": mapping.get((subj, n), mapping.get(n, n)),
                        "reference": r and r[0],
                        "raw": b0 and b0[0], "now": b1 and b1[0]}
                if b0 == r and b1 != r:
                    worse.append(case)
                elif b0 != r and b1 == r:
                    better.append(case)
            if vname in SNAPS:
                unsnapped = [i for i in model_ans
                             if mapping[(ans[i][1], L.normalize_meaning(ans[i][2]))]
                             == L.normalize_meaning(ans[i][2])]
                words = [i for i in unsnapped if not dom.unknown(L.normalize_meaning(ans[i][2]))]
                res[f"{vname}_unsnapped"] = {
                    "answers": len(unsnapped),
                    "agree": sum(key(ref_labels[i]) == key(got[i]) for i in unsnapped),
                    "real_words_only": {"answers": len(words), "agree": sum(
                        key(ref_labels[i]) == key(got[i]) for i in words)}}
                # Every disagreement with the sink, for Dave to judge.
                res[f"{vname}_disagreements"] = [
                    {"subject": subj, "characters": terrain.characters.get(subj),
                     "typed": L.normalize_meaning(t), "snapped_to": mapping.get((subj, L.normalize_meaning(t))),
                     "sink": key(ref_labels[i]) and key(ref_labels[i])[0],
                     "phone": key(got[i]) and key(got[i])[0]}
                    for i, (_, subj, t) in enumerate(ans) if key(ref_labels[i]) != key(got[i])]
            res[vname] = {"agree": agree, "answers": len(ans), "agree_reaching_model": agree_model,
                          "reaching_model": len(model_ans), "fixed_vs_raw": len(better),
                          "broken_vs_raw": len(worse), "broken": worse, "fixed": better}
        report["results"][name] = res
        print(name, {v: (r["agree"], r["agree_reaching_model"], r["fixed_vs_raw"],
                         r["broken_vs_raw"]) for v, r in res.items() if isinstance(r, dict) and "fixed_vs_raw" in r},
              flush=True)
    Path(a.out).write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print("changed:", report["changed"], "reaching model:", report["changed_reaching_model"])


if __name__ == "__main__":
    main()
