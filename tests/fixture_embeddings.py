"""A stand-in for T4a's meaning vectors, so that tests need no model.

It is not a model. Each meaning's vector is its character trigrams hashed into 16 dimensions,
so meanings that share letters come out near ("to raise" and "raise", "outside" and "outer
side"): enough to exercise everything the build does with vectors, and deterministic
everywhere, since it is built from sha256 and float32. Its recipe says what it is, and the
format fixture carries that recipe.

`write` puts it into a file with the schema neural/vectors.py writes, for the reader's tests.
"""

import hashlib
import json
import math
import sqlite3
import struct

from terrain import store
from terrain.embeddings import Embeddings
from terrain.text import MEANING_RULE, normalize_meaning

KEY = "fixture-trigrams"
DIMENSIONS = 16
NEIGHBOURS = 100
RECIPE = {"configuration": KEY, "model": KEY, "dimensions": DIMENSIONS, "unit_length": True,
          "dtype": "float32, little-endian",
          "name": "A test stand-in, not a model: character trigrams hashed into 16 dimensions"}
CALIBRATION = {"note": "none: a stand-in has no benchmark"}


def vector(text):
    """The unit-length float32 vector of one string, as little-endian bytes."""
    counts = [0.0] * DIMENSIONS
    padded = f"  {text} "
    for i in range(len(padded) - 2):
        h = hashlib.sha256(padded[i:i + 3].encode("utf-8")).digest()
        counts[h[0] % DIMENSIONS] += 1.0 if h[1] & 1 else -1.0
    norm = math.sqrt(sum(c * c for c in counts)) or 1.0
    return struct.pack(f"<{DIMENSIONS}f", *(c / norm for c in counts))


def _values(blob):
    return struct.unpack(f"<{DIMENSIONS}f", blob)


def cosine(x, y):
    return sum(a * b for a, b in zip(_values(x), _values(y)))


def embeddings(subjects, texts=None):
    """Embeddings of every distinct meaning of `subjects` (or of `texts`), with each one's
    NEIGHBOURS nearest others."""
    texts = sorted(texts if texts is not None else
                   {normalize_meaning(m.text) for s in subjects for m in s.meanings})
    vectors = {t: vector(t) for t in texts}
    neighbours = {}
    for t in texts:
        scored = sorted(((-cosine(vectors[t], vectors[o]), o) for o in texts if o != t))
        neighbours[t] = [(o, -c) for c, o in scored[:NEIGHBOURS]]
    return Embeddings(KEY, RECIPE, CALIBRATION, vectors, neighbours)


def record(emb):
    content = {t: v.hex() for t, v in sorted(emb.vectors.items())}
    digest = hashlib.sha256(store.canonical_json(content).encode()).hexdigest()
    return {"key": "meaning_vectors", "name": "Meaning vectors stand-in, for kanji-terrain's tests",
            "version": "fixture", "sha256": digest,
            "licence": "ours: written for these tests; built from the fixture's meanings",
            "licence_checked": "2026-09-25", "redistributable": False,
            "path": "tests/fixture_embeddings.py"}


def write(path, emb):
    """A vectors file with neural/vectors.py's schema."""
    texts = sorted(emb.vectors)
    ids = {t: i for i, t in enumerate(texts)}
    db = sqlite3.connect(path)
    try:
        with db:
            db.executescript("""
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
                CREATE TABLE text (id INTEGER PRIMARY KEY, text TEXT NOT NULL UNIQUE,
                                   vector BLOB NOT NULL);
                CREATE TABLE neighbour (id INTEGER PRIMARY KEY, ids BLOB NOT NULL,
                                        cosines BLOB NOT NULL);""")
            db.executemany("INSERT INTO meta VALUES (?, ?)", [
                ("configuration", json.dumps(emb.key)), ("recipe", json.dumps(emb.recipe)),
                ("calibration", json.dumps(emb.calibration)),
                ("input", json.dumps({"meaning_rule": MEANING_RULE, "texts": len(texts)}))])
            db.executemany("INSERT INTO text VALUES (?, ?, ?)",
                           [(ids[t], t, emb.vectors[t]) for t in texts])
            db.executemany("INSERT INTO neighbour VALUES (?, ?, ?)", [
                (ids[t], struct.pack(f"<{len(n)}i", *(ids[o] for o, _ in n)),
                 struct.pack(f"<{len(n)}d", *(c for _, c in n)))
                for t, n in ((t, emb.neighbours[t]) for t in texts)])
    finally:
        db.close()
    return path
