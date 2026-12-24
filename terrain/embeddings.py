"""T4a, its neural half: the meaning vectors a model run made, and `close_meaning`.

The build runs no model (BRIEF.md §3). `python -m neural embed` (neural/README.md) wrote a
vectors file: every distinct meaning in WaniKani's answer lists, normalized by the meaning
rule, with its unit-length vector and its nearest others by cosine. sources.lock.json pins the
file like a dataset. The build copies the vectors into `meaning_vector` and the recipe into
`embedding_model`, and derives `close_meaning` from the neighbour lists, computing no cosine
of its own: the file's are the model's measurements, kept as it gives them (FORMAT.md, "never
one score of the terrain's own").

`close_meaning` joins two subjects whose English is near without being the same: they share
no accepted meaning (a shared one is `shared_meaning`), and one of them is among the other's
K nearest subjects, ranked by the closest pair of their accepted meanings. 領 (Territory) and 域
(Region) are the case it was built for (practice-sink TAXONOMY.md §11c). Each side also says
whether it would mark the other's closest meaning right, by the device's check (T4a.1): where it
would, a confusion of the pair can never become a marked error on the meaning axis.
"""

import json
import sqlite3
import sys
from array import array
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .relations import MeaningCheck, Relation
from .text import MEANING_RULE, normalize_meaning

SOURCE = "meaning_vectors"
WANIKANI = "wanikani"
K = 10  # each subject's nearest, as Yencken's lists keep ten


@dataclass(frozen=True)
class Embeddings:
    """A vectors file, read (or a test's stand-in)."""
    key: str  # the configuration
    recipe: dict  # what decides the numbers (neural/embedder.py)
    calibration: dict  # the benchmark's cosines for this configuration (neural/benchmark.py)
    vectors: dict  # normalized meaning -> vector, as little-endian float32 bytes
    neighbours: dict  # normalized meaning -> [(other meaning, cosine)], nearest first


def _floats(blob, code):
    values = array(code)
    values.frombytes(blob)
    if sys.byteorder == "big":
        values.byteswap()
    return values


def load(path):
    """The Embeddings of a vectors file written by neural/vectors.py."""
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        meta = {k: json.loads(v) for k, v in db.execute("SELECT key, value FROM meta")}
        if meta["input"]["meaning_rule"] != MEANING_RULE:
            raise ValueError(f"{path}: its meanings were normalized by "
                             f"{meta['input']['meaning_rule']}, the build uses {MEANING_RULE}")
        texts, vectors = {}, {}
        for tid, text, vector in db.execute("SELECT id, text, vector FROM text ORDER BY id"):
            texts[tid] = text
            vectors[text] = bytes(vector)
        neighbours = {}
        for tid, ids, cosines in db.execute("SELECT id, ids, cosines FROM neighbour ORDER BY id"):
            neighbours[texts[tid]] = [(texts[i], c) for i, c in
                                      zip(_floats(ids, "i"), _floats(cosines, "d"))]
    finally:
        db.close()
    return Embeddings(meta["configuration"], meta["recipe"], meta.get("calibration", {}),
                      vectors, neighbours)


def vector_rows(subject_meanings, emb, notes):
    """`meaning_vector`: a vector for every distinct meaning in the answer lists that the file
    has one for. A meaning WaniKani added since the model ran has none: noted, and the next model
    run adds it."""
    rows = []
    for text in sorted({m["normalized"] for m in subject_meanings}):
        if text in emb.vectors:
            rows.append({"model": emb.key, "text": text, "vector": emb.vectors[text]})
        else:
            notes.add("meaning_without_a_vector", text, limit=20)
    return rows


def model_rows(emb):
    return [{"key": emb.key, "recipe": emb.recipe, "calibration": emb.calibration}]


def _cosines(emb):
    """{(x, y): the model run's cosine}, for every listed pair, x < y. Each list gives the cosine
    from its own side; where both list a pair, the list of the meaning that sorts first says."""
    out = {}
    for a in sorted(emb.neighbours, reverse=True):
        for b, c in emb.neighbours[a]:
            out[(a, b) if a < b else (b, a)] = c
    return out


def close_meanings(subjects, emb, notes, k=K, check=None):
    """`close_meaning` relations, from the neighbour lists."""
    check = check or MeaningCheck(subjects)
    accepted = {s.id: {normalize_meaning(m.text) for m in s.meanings if m.accepted}
                for s in subjects}
    by_text = defaultdict(set)
    for sid, texts in accepted.items():
        for text in texts:
            by_text[text].add(sid)
    cosine = _cosines(emb)
    best = {}  # subject -> {other: (cosine, its meaning, the other's meaning)}
    for sid in sorted(accepted):
        mine, found = accepted[sid], {}
        for a in sorted(mine):
            for b, _ in emb.neighbours.get(a, ()):
                if b in mine:
                    continue
                c = cosine[(a, b) if a < b else (b, a)]
                for other in by_text.get(b, ()):
                    if other == sid or accepted[other] & mine:
                        continue  # one subject, or a shared meaning (`shared_meaning`)
                    current = found.get(other)
                    if current is None or (-c, a, b) < (-current[0], current[1], current[2]):
                        found[other] = (c, a, b)
        if not found:
            notes.add("close_meaning_nothing_near", sid, limit=10)
        best[sid] = found
    ranks = {}
    for sid, found in best.items():
        position = {}
        for i, c in enumerate(sorted((c for c, _, _ in found.values()), reverse=True)):
            position.setdefault(c, i + 1)
        ranks[sid] = {other: position[c] for other, (c, _, _) in found.items()}
    pairs = {(min(sid, other), max(sid, other))
             for sid, ranked in ranks.items() for other, rank in ranked.items() if rank <= k}
    out = []
    for a, b in sorted(pairs):
        candidates = []
        if b in best[a]:
            c, x, y = best[a][b]
            candidates.append((-c, x, y))
        if a in best[b]:
            c, y, x = best[b][a]
            candidates.append((-c, x, y))
        c, x, y = min(candidates)
        out.append(Relation(a, b, "close_meaning", {
            "a_meaning": x, "b_meaning": y, "cosine": round(-c, 4),
            "a_ranks_b": ranks[a].get(b), "b_ranks_a": ranks[b].get(a),
            "a_accepts_b_meaning": check.accepts(a, y),
            "b_accepts_a_meaning": check.accepts(b, x)},
            (SOURCE, WANIKANI)))
    return out
