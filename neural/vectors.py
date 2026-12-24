"""The vectors file: what a model run hands the build (terrain/embeddings.py reads it).

- meta (key, JSON value): `configuration`, `recipe` (neural/embedder.py), `input` (the meaning
  rule, how many strings, and the sha256 of their sorted list), `calibration` (the benchmark's
  cosines for this configuration, neural/benchmark.py).
- text (id, text, vector): every string, sorted, with its unit-length vector as little-endian
  float32.
- neighbour (id, ids, cosines): each string's NEIGHBOURS nearest others by cosine, nearest
  first, equal cosines by id: little-endian int32 ids and float64 cosines. A pair's cosine is
  computed once, from the vectors in id order, so both of its lists give the same value.

Written through an in-memory database and VACUUM INTO, as the terrain file is, so the same
vectors always give the same bytes from the same SQLite.
"""

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import numpy as np

NEIGHBOURS = 100
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE text (id INTEGER PRIMARY KEY, text TEXT NOT NULL UNIQUE, vector BLOB NOT NULL);
CREATE TABLE neighbour (id INTEGER PRIMARY KEY REFERENCES text (id), ids BLOB NOT NULL,
                        cosines BLOB NOT NULL);
"""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def texts_digest(texts):
    return hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()


def nearest(matrix, n=NEIGHBOURS, block=512):
    """(ids, cosines): each row's n nearest other rows, nearest first, ties by id."""
    v = matrix.astype(np.float64)
    count = len(v)
    n = min(n, count - 1)
    ids = np.empty((count, n), dtype=np.int64)
    for start in range(0, count, block):
        stop = min(start + block, count)
        sims = v[start:stop] @ v.T
        sims[np.arange(stop - start), np.arange(start, stop)] = -np.inf
        # Sorting only what can be among the n nearest: everything at least as near as the
        # n-th nearest, ties included, so the order is exactly a full sort's (by cosine, then
        # by id), at a fraction of the cost.
        threshold = -np.partition(-sims, n - 1, axis=1)[:, n - 1]
        for r in range(stop - start):
            candidates = np.flatnonzero(sims[r] >= threshold[r])
            ids[start + r] = candidates[np.lexsort((candidates, -sims[r, candidates]))][:n]
    # One cosine per pair, from the vectors in id order, so that both lists agree exactly.
    # In blocks of rows: gathering every pair's two vectors at once would take gigabytes.
    cos = np.empty((count, n), dtype=np.float64)
    for start in range(0, count, block):
        stop = min(start + block, count)
        rows = np.repeat(np.arange(start, stop), n)
        pairs = ids[start:stop].ravel()
        lo, hi = np.minimum(rows, pairs), np.maximum(rows, pairs)
        cos[start:stop] = np.einsum("ij,ij->i", v[lo], v[hi]).reshape(stop - start, n)
    for i in range(count):  # re-sort by the pair cosines (they can differ in the last bits)
        order = np.lexsort((ids[i], -cos[i]))
        ids[i], cos[i] = ids[i][order], cos[i][order]
    return ids, cos


def write(path, configuration, recipe, texts, matrix, calibration, meaning_rule):
    """Write the vectors file at `path` (replacing it atomically)."""
    if list(texts) != sorted(set(texts)):
        raise ValueError("texts must be sorted and distinct")
    ids, cos = nearest(matrix)
    path = Path(path)
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA page_size = 4096")
        with db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?, ?)", sorted({
                "configuration": canonical(configuration),
                "recipe": canonical(recipe),
                "input": canonical({"meaning_rule": meaning_rule, "texts": len(texts),
                                    "sha256": texts_digest(texts)}),
                "calibration": canonical(calibration),
            }.items()))
            db.executemany("INSERT INTO text VALUES (?, ?, ?)", (
                (i, t, matrix[i].astype("<f4").tobytes()) for i, t in enumerate(texts)))
            db.executemany("INSERT INTO neighbour VALUES (?, ?, ?)", (
                (i, ids[i].astype("<i4").tobytes(), cos[i].astype("<f8").tobytes())
                for i in range(len(texts))))
        tmp = path.with_name(path.name + ".tmp")
        if tmp.exists():
            tmp.unlink()
        db.execute("VACUUM INTO ?", (str(tmp),))
    finally:
        db.close()
    os.replace(tmp, path)
    return path


def read_vectors(path):
    """(meta, texts, matrix) of a vectors file."""
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        meta = {k: json.loads(v) for k, v in db.execute("SELECT key, value FROM meta")}
        rows = db.execute("SELECT text, vector FROM text ORDER BY id").fetchall()
    finally:
        db.close()
    matrix = np.stack([np.frombuffer(v, dtype="<f4") for _, v in rows])
    return meta, [t for t, _ in rows], matrix
