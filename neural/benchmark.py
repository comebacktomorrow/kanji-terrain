"""The benchmark that chose T4a's configuration: neural/README.md has the protocol, written
before any configuration was scored. Reference data only: JMdict's English and WaniKani's
meanings and relations as a built terrain file holds them.
"""

import json
import random
import re
import sqlite3
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

from terrain import jmdict, sources
from terrain.text import normalize_meaning

from . import models
from .embedder import Embedder

SEED = 20260925
WORDS = re.compile(r"^[a-z]+( [a-z]+){0,3}$")
N_NEAR, N_SAME, N_TYPO = 3000, 3000, 1000
MARGIN = 0.01
QUANTILES = (5, 25, 50, 75, 95)
REPO = Path(__file__).resolve().parent.parent
REPORT = REPO / "neural" / "BENCHMARK.md"
RESULTS = REPO / "neural" / "benchmark.json"


def _open(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def _senses(lexicon, db):
    """[(entry, sense, [glosses])]: the plain glosses that pass WORDS, of JMdict entries spelled
    like a WaniKani word."""
    entries = set()
    for characters, stype in db.execute(
            "SELECT characters, type FROM subject WHERE type IN "
            "('vocabulary', 'kana_vocabulary') AND characters IS NOT NULL ORDER BY id"):
        index = lexicon.by_kanji if stype == "vocabulary" else lexicon.by_kana
        entries |= index.get(characters.strip("〜"), set())
    out = []
    for e in sorted(entries, key=int):
        for sense in lexicon.entries[e].senses:
            glosses = sorted(_passing({normalize_meaning(t) for t, kind in sense.glosses
                                       if kind is None}))
            if glosses:
                out.append((e, sense.number, glosses))
    return out


def _passing(texts):
    return {t for t in texts if WORDS.match(t)}


def _pairs_within(groups):
    return sorted({(x, y) for g in groups for i, x in enumerate(g) for y in g[i + 1:] if x != y})


def build_sets(terrain, lexicon):
    rng = random.Random(SEED)
    db = _open(terrain)
    try:
        senses = _senses(lexicon, db)
        accepted = defaultdict(set)
        for sid, text in db.execute("SELECT subject, normalized FROM subject_meaning "
                                    "WHERE accepted = 1 ORDER BY subject, position"):
            if WORDS.match(text):
                accepted[sid].add(text)
        primary = {sid: text for sid, text in db.execute(
            "SELECT subject, normalized FROM subject_meaning WHERE meaning_type = 'primary' "
            "ORDER BY subject, position")}
        antonyms = db.execute("SELECT a, b FROM relation WHERE type = 'antonym' "
                              "ORDER BY a, b").fetchall()
        version = db.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()[0]
    finally:
        db.close()

    near_all = _pairs_within([g for _, _, g in senses])
    near = sorted(rng.sample(near_all, min(N_NEAR, len(near_all))))
    together = defaultdict(set)
    for _, _, g in senses:
        for x in g:
            together[x] |= set(g)
    pool = sorted({x for _, _, g in senses for x in g})
    verbs = [t for t in pool if t.startswith("to ")]
    others = [t for t in pool if not t.startswith("to ")]
    far = []
    for x, y in near:
        choices = verbs if y.startswith("to ") else others
        while True:
            z = rng.choice(choices)
            if z != x and z not in together[x]:
                break
        far.append((x, z))
    same_all = _pairs_within([sorted(accepted[s]) for s in sorted(accepted)])
    same = sorted(rng.sample(same_all, min(N_SAME, len(same_all))))
    antonym = sorted({tuple(sorted((primary[a], primary[b]))) for a, b in antonyms
                      if a in primary and b in primary and primary[a] != primary[b]
                      and WORDS.match(primary[a]) and WORDS.match(primary[b])})
    singles = sorted({t for texts in accepted.values() for t in texts
                      if " " not in t and len(t) >= 6})
    typo = []
    for word in sorted(rng.sample(singles, min(N_TYPO, len(singles)))):
        i = rng.randrange(1, len(word) - 1)
        typo.append((word[:i] + word[i + 1:], word))
    return {"near": near, "far": far, "same_subject": same, "antonym": antonym,
            "typo": typo}, {"terrain": version, "near_pairs_available": len(near_all),
                            "same_subject_pairs_available": len(same_all),
                            "jmdict_senses": len(senses)}


def auc(positive, negative):
    """The chance that a random positive scores above a random negative, ties counting half."""
    scores = np.concatenate([positive, negative])
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores))
    sorted_scores = scores[order]
    i = 0
    while i < len(scores):
        j = i
        while j + 1 < len(scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    n_pos, n_neg = len(positive), len(negative)
    return float((ranks[:n_pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def score(config_key, sets, log=print):
    embedder = Embedder(config_key)
    texts = sorted({t for pairs in sets.values() for pair in pairs for t in pair})
    started = time.time()
    matrix = embedder.embed_all(texts, log=log)
    elapsed = time.time() - started
    index = {t: i for i, t in enumerate(texts)}
    cos = {name: np.array([float(matrix[index[x]] @ matrix[index[y]]) for x, y in pairs])
           for name, pairs in sets.items()}
    near_median = float(np.median(cos["near"]))
    return {
        "configuration": config_key,
        "model": embedder.config["model"],
        "parameters": embedder.model["parameters"],
        "auc_near_far": round(auc(cos["near"], cos["far"]), 4),
        "auc_same_subject_far": round(auc(cos["same_subject"], cos["far"]), 4),
        "typo_at_or_above_near_median": round(float((cos["typo"] >= near_median).mean()), 4),
        "antonym_at_or_above_near_median": round(float((cos["antonym"] >= near_median).mean()),
                                                 4),
        "quantiles": {name: [round(float(q), 4) for q in np.percentile(values, QUANTILES)]
                      for name, values in cos.items()},
        "strings": len(texts),
        "seconds_per_string": round(elapsed / len(texts), 4),
    }


def _size(result):
    return int(re.match(r"\d+", result["parameters"]).group())


def choose(results):
    """neural/README.md's rule: the best near/far AUC, but the smallest model within MARGIN of
    it, and an equal AUC to the better same_subject/far AUC."""
    best = max(r["auc_near_far"] for r in results)
    close = [r for r in results if r["auc_near_far"] >= best - MARGIN]
    smallest = min(_size(r) for r in close)
    candidates = [r for r in close if _size(r) == smallest]
    return max(candidates, key=lambda r: (round(r["auc_near_far"], 3),
                                          r["auc_same_subject_far"]))["configuration"]


def report(results, chosen, info, sets):
    lines = [
        "# The benchmark's result",
        "",
        f"Run {date.today().isoformat()} by `python -m neural benchmark`, to the protocol in "
        "neural/README.md. Terrain file "
        f"`{info['terrain']}`; JMdict {info['jmdict']}; seed {SEED}.",
        "",
        "Sets: " + ", ".join(f"`{k}` {len(v):,} pairs" for k, v in sets.items())
        + f" ({info['near_pairs_available']:,} near pairs and "
        f"{info['same_subject_pairs_available']:,} same-subject pairs to draw from).",
        "",
        "| Configuration | Size | near/far AUC | same-subject/far AUC | typos ≥ near median "
        "| antonyms ≥ near median | s per string |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| `{r['configuration']}` | {r['parameters'].split(' ')[0]} "
                     f"| {r['auc_near_far']:.4f} | {r['auc_same_subject_far']:.4f} "
                     f"| {r['typo_at_or_above_near_median']:.3f} "
                     f"| {r['antonym_at_or_above_near_median']:.3f} "
                     f"| {r['seconds_per_string']:.3f} |")
    lines += ["", f"**Chosen by the rule: `{chosen}`.**", "",
              "Cosine quantiles (5, 25, 50, 75, 95%) per set:", "",
              "| Configuration | " + " | ".join(sets) + " |",
              "|---|" + "---|" * len(sets)]
    for r in results:
        lines.append(f"| `{r['configuration']}` | " + " | ".join(
            " ".join(f"{q:.2f}" for q in r["quantiles"][name]) for name in sets) + " |")
    return "\n".join(lines) + "\n"


def run(configurations=None, terrain=None, cache=None, log=print):
    spec = models.load()
    configurations = configurations or list(spec["configurations"])
    lock = sources.load_lock()
    lexicon = jmdict.load(sources.require("jmdict", lock)[0])
    sets, info = build_sets(terrain, lexicon)
    info["jmdict"] = lock["sources"]["jmdict"]["version"]
    log("sets: " + ", ".join(f"{k} {len(v)}" for k, v in sets.items()))
    results = []
    for key in configurations:
        log(f"{key}: scoring")
        results.append(score(key, sets, log=log))
        log(f"{key}: near/far AUC {results[-1]['auc_near_far']}")
    chosen = choose(results)
    RESULTS.write_text(json.dumps({"seed": SEED, "info": info, "chosen": chosen,
                                   "results": results}, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")
    REPORT.write_text(report(results, chosen, info, sets), encoding="utf-8")
    log(f"chosen: {chosen}; wrote {REPORT.relative_to(REPO)} and {RESULTS.relative_to(REPO)}")
    return 0
