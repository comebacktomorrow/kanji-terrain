"""The terrain file: its schema, a deterministic writer, and a canonical text dump.

FORMAT.md describes the same tables for consumers. The writer fills an in-memory database in
a fixed order and then copies it out with VACUUM INTO, so the same content always gives the
same bytes from the same SQLite library. `dump` is the comparison that survives a change of
library.
"""

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from . import FORMAT_VERSION

# "KTRN": identifies a terrain file to `file(1)` and to anyone reading the header.
APPLICATION_ID = 0x4B54524E

SCHEMA = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE source (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    licence TEXT NOT NULL,
    licence_checked TEXT NOT NULL,
    redistributable INTEGER NOT NULL CHECK (redistributable IN (0, 1))
) WITHOUT ROWID;

CREATE TABLE subject (
    id INTEGER PRIMARY KEY,
    type TEXT NOT NULL CHECK (type IN ('radical', 'kanji', 'vocabulary', 'kana_vocabulary')),
    level INTEGER NOT NULL,
    characters TEXT,
    component_of_count INTEGER NOT NULL
);

CREATE TABLE relation (
    a INTEGER NOT NULL REFERENCES subject (id),
    b INTEGER NOT NULL REFERENCES subject (id),
    type TEXT NOT NULL,
    dimension TEXT NOT NULL,
    directed INTEGER NOT NULL CHECK (directed IN (0, 1)),
    evidence TEXT NOT NULL,
    sources TEXT NOT NULL,
    PRIMARY KEY (type, a, b),
    CHECK (a <> b),
    CHECK (directed = 1 OR a < b)
) WITHOUT ROWID;

CREATE INDEX relation_by_a ON relation (a, type);
CREATE INDEX relation_by_b ON relation (b, type);

CREATE TABLE word_reading (
    subject INTEGER NOT NULL REFERENCES subject (id),
    reading TEXT NOT NULL,
    aligned INTEGER NOT NULL CHECK (aligned IN (0, 1)),
    method TEXT,
    irregular TEXT NOT NULL,
    jmdict TEXT NOT NULL,
    sources TEXT NOT NULL,
    PRIMARY KEY (subject, reading)
) WITHOUT ROWID;

CREATE TABLE alignment (
    subject INTEGER NOT NULL,
    reading TEXT NOT NULL,
    position INTEGER NOT NULL,
    characters TEXT NOT NULL,
    kana TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('kanji', 'kanji_group', 'kana')),
    kanji INTEGER REFERENCES subject (id),
    base_reading TEXT,
    reading_type TEXT,
    changes TEXT,
    PRIMARY KEY (subject, reading, position),
    FOREIGN KEY (subject, reading) REFERENCES word_reading (subject, reading)
) WITHOUT ROWID;

CREATE INDEX alignment_by_kanji ON alignment (kanji, subject);

CREATE TABLE kanji_info (
    subject INTEGER PRIMARY KEY REFERENCES subject (id),
    grade INTEGER,
    strokes INTEGER,
    frequency INTEGER,
    jlpt INTEGER,
    radical INTEGER,
    phonetic TEXT,
    sources TEXT NOT NULL
);

CREATE TABLE subject_reading (
    subject INTEGER NOT NULL REFERENCES subject (id),
    position INTEGER NOT NULL,
    reading TEXT NOT NULL,
    hiragana TEXT NOT NULL,
    is_primary INTEGER NOT NULL CHECK (is_primary IN (0, 1)),
    reading_type TEXT,
    accepted INTEGER NOT NULL CHECK (accepted IN (0, 1)),
    PRIMARY KEY (subject, position)
) WITHOUT ROWID;

CREATE INDEX subject_reading_by_hiragana ON subject_reading (hiragana);

CREATE TABLE subject_meaning (
    subject INTEGER NOT NULL REFERENCES subject (id),
    position INTEGER NOT NULL,
    meaning TEXT NOT NULL,
    meaning_type TEXT NOT NULL,
    accepted INTEGER NOT NULL CHECK (accepted IN (0, 1)),
    normalized TEXT NOT NULL,
    PRIMARY KEY (subject, position)
) WITHOUT ROWID;

CREATE INDEX subject_meaning_by_normalized ON subject_meaning (normalized);

CREATE TABLE part_of_speech (
    subject INTEGER NOT NULL REFERENCES subject (id),
    position INTEGER NOT NULL,
    part_of_speech TEXT NOT NULL,
    PRIMARY KEY (subject, position)
) WITHOUT ROWID;

CREATE TABLE dictionary_meaning (
    subject INTEGER NOT NULL REFERENCES subject (id),
    position INTEGER NOT NULL,
    source TEXT NOT NULL,
    entry TEXT,
    sense INTEGER,
    lookup TEXT NOT NULL CHECK (lookup IN ('character', 'word', 'core', 'kana')),
    gloss TEXT NOT NULL,
    gloss_type TEXT,
    normalized TEXT NOT NULL,
    sense_tags TEXT,
    PRIMARY KEY (subject, position)
) WITHOUT ROWID;

CREATE INDEX dictionary_meaning_by_normalized ON dictionary_meaning (normalized);

CREATE TABLE embedding_model (
    key TEXT PRIMARY KEY,
    recipe TEXT NOT NULL,
    calibration TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE meaning_vector (
    model TEXT NOT NULL REFERENCES embedding_model (key),
    text TEXT NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (model, text)
);

CREATE TABLE layout (
    subject INTEGER NOT NULL REFERENCES subject (id),
    position INTEGER NOT NULL,
    element TEXT,
    path TEXT NOT NULL,
    depth INTEGER NOT NULL,
    strokes TEXT NOT NULL,
    parts TEXT,
    original TEXT,
    PRIMARY KEY (subject, position)
) WITHOUT ROWID;

CREATE INDEX layout_by_element ON layout (element, path);

CREATE TABLE stroke (
    subject INTEGER NOT NULL REFERENCES subject (id),
    stroke INTEGER NOT NULL,
    type TEXT,
    path TEXT NOT NULL,
    points TEXT NOT NULL,
    PRIMARY KEY (subject, stroke)
) WITHOUT ROWID;

CREATE TABLE layout_element (
    element TEXT PRIMARY KEY,
    kanji INTEGER REFERENCES subject (id),
    radical INTEGER REFERENCES subject (id),
    in_kanji INTEGER NOT NULL,
    in_kanji_top_level INTEGER NOT NULL
) WITHOUT ROWID;

CREATE TABLE similar_part (
    a TEXT NOT NULL,
    b TEXT NOT NULL,
    evidence TEXT NOT NULL,
    sources TEXT NOT NULL,
    PRIMARY KEY (a, b),
    CHECK (a < b)
) WITHOUT ROWID;

CREATE TABLE atlas_map (
    map TEXT PRIMARY KEY,
    recipe TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE atlas_level (
    map TEXT NOT NULL REFERENCES atlas_map (map),
    level INTEGER NOT NULL,
    name TEXT NOT NULL,
    regions INTEGER NOT NULL,
    description TEXT NOT NULL,
    PRIMARY KEY (map, level)
) WITHOUT ROWID;

CREATE TABLE atlas_region (
    map TEXT NOT NULL,
    level INTEGER NOT NULL,
    region INTEGER NOT NULL,
    parent INTEGER,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    radius REAL NOT NULL,
    linked INTEGER NOT NULL CHECK (linked IN (0, 1)),
    members INTEGER NOT NULL,
    pieces INTEGER,
    PRIMARY KEY (map, region),
    FOREIGN KEY (map, level) REFERENCES atlas_level (map, level),
    FOREIGN KEY (map, parent) REFERENCES atlas_region (map, region)
) WITHOUT ROWID;

CREATE TABLE atlas_border (
    map TEXT NOT NULL REFERENCES atlas_map (map),
    level INTEGER NOT NULL,
    a INTEGER NOT NULL,
    b INTEGER NOT NULL,
    touching INTEGER NOT NULL,
    PRIMARY KEY (map, level, a, b),
    FOREIGN KEY (map, a) REFERENCES atlas_region (map, region),
    FOREIGN KEY (map, b) REFERENCES atlas_region (map, region),
    CHECK (a < b)
) WITHOUT ROWID;

CREATE TABLE atlas_position (
    map TEXT NOT NULL REFERENCES atlas_map (map),
    subject INTEGER NOT NULL REFERENCES subject (id),
    x REAL NOT NULL,
    y REAL NOT NULL,
    placed INTEGER NOT NULL CHECK (placed IN (0, 1)),
    stale INTEGER NOT NULL CHECK (stale IN (0, 1)),
    source_shift REAL,
    flagged INTEGER NOT NULL CHECK (flagged IN (0, 1)),
    PRIMARY KEY (map, subject)
) WITHOUT ROWID;

CREATE TABLE atlas_member (
    map TEXT NOT NULL,
    subject INTEGER NOT NULL REFERENCES subject (id),
    region INTEGER NOT NULL,
    PRIMARY KEY (map, subject),
    FOREIGN KEY (map, region) REFERENCES atlas_region (map, region)
) WITHOUT ROWID;

CREATE INDEX atlas_member_by_region ON atlas_member (map, region);

CREATE VIEW neighbour AS
    SELECT a AS subject, b AS other, type, dimension,
           CASE directed WHEN 1 THEN 'to' ELSE 'both' END AS direction, evidence, sources
      FROM relation
    UNION ALL
    SELECT b AS subject, a AS other, type, dimension,
           CASE directed WHEN 1 THEN 'from' ELSE 'both' END AS direction, evidence, sources
      FROM relation;
"""

TABLES = ("meta", "source", "subject", "relation", "word_reading", "alignment", "kanji_info",
          "subject_reading", "subject_meaning", "part_of_speech", "dictionary_meaning",
          "embedding_model", "meaning_vector", "layout", "stroke", "layout_element", "similar_part",
          "atlas_map", "atlas_level", "atlas_region", "atlas_border", "atlas_position",
          "atlas_member")
ORDER = {"meta": "key", "source": "key", "subject": "id", "relation": "type, a, b",
         "word_reading": "subject, reading", "alignment": "subject, reading, position",
         "kanji_info": "subject", "subject_reading": "subject, position",
         "subject_meaning": "subject, position", "part_of_speech": "subject, position",
         "dictionary_meaning": "subject, position", "embedding_model": "key",
         "meaning_vector": "model, text", "layout": "subject, position", "stroke": "subject, stroke",
         "layout_element": "element", "similar_part": "a, b", "atlas_map": "map",
         "atlas_level": "map, level", "atlas_region": "map, region",
         "atlas_border": "map, level, a, b",
         "atlas_position": "map, subject", "atlas_member": "map, subject"}


@dataclass(frozen=True)
class Content:
    """What a terrain file holds. build.Assembly carries the same fields."""
    meta: dict
    sources: list
    subjects: list
    component_of_count: dict
    relations: list
    words: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    kanji_info: list = field(default_factory=list)
    subject_readings: list = field(default_factory=list)
    subject_meanings: list = field(default_factory=list)
    parts_of_speech: list = field(default_factory=list)
    dictionary_meanings: list = field(default_factory=list)
    embedding_models: list = field(default_factory=list)
    meaning_vectors: list = field(default_factory=list)
    layout: list = field(default_factory=list)
    layout_elements: list = field(default_factory=list)
    similar_parts: list = field(default_factory=list)
    strokes: list = field(default_factory=list)
    atlas_maps: list = field(default_factory=list)
    atlas_levels: list = field(default_factory=list)
    atlas_regions: list = field(default_factory=list)
    atlas_borders: list = field(default_factory=list)
    atlas_positions: list = field(default_factory=list)
    atlas_members: list = field(default_factory=list)


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_or_null(value):
    return None if value is None else canonical_json(value)


def _rows(c):
    return {
        "meta": sorted(c.meta.items()),
        "source": [(s["key"], s["name"], s["version"], s["sha256"], s["licence"],
                    s["licence_checked"], int(s["redistributable"]))
                   for s in sorted(c.sources, key=lambda s: s["key"])],
        "subject": [(s.id, s.type, s.level, s.characters, c.component_of_count.get(s.id, 0))
                    for s in sorted(c.subjects, key=lambda s: s.id)],
        "relation": [(r.a, r.b, r.type, r.dimension, int(r.directed), canonical_json(r.evidence),
                      canonical_json(list(r.sources)))
                     for r in sorted(c.relations, key=lambda r: r.key)],
        "word_reading": [(w["subject"], w["reading"], int(w["aligned"]), w["method"],
                          canonical_json(w["irregular"]), canonical_json(w["jmdict"]),
                          canonical_json(w["sources"]))
                         for w in sorted(c.words, key=lambda w: (w["subject"], w["reading"]))],
        "alignment": [(a["subject"], a["reading"], a["position"], a["characters"], a["kana"],
                       a["kind"], a["kanji"], a["base_reading"], a["reading_type"],
                       _json_or_null(a["changes"]))
                      for a in sorted(c.segments,
                                      key=lambda a: (a["subject"], a["reading"], a["position"]))],
        "kanji_info": [(k["subject"], k["grade"], k["strokes"], k["frequency"], k["jlpt"],
                        k["radical"], k["phonetic"], canonical_json(k["sources"]))
                       for k in sorted(c.kanji_info, key=lambda k: k["subject"])],
        "subject_reading": [(r["subject"], r["position"], r["reading"], r["hiragana"],
                             int(r["is_primary"]), r["reading_type"], int(r["accepted"]))
                            for r in sorted(c.subject_readings,
                                            key=lambda r: (r["subject"], r["position"]))],
        "subject_meaning": [(m["subject"], m["position"], m["meaning"], m["meaning_type"],
                             int(m["accepted"]), m["normalized"])
                            for m in sorted(c.subject_meanings,
                                            key=lambda m: (m["subject"], m["position"]))],
        "part_of_speech": [(p["subject"], p["position"], p["part_of_speech"])
                           for p in sorted(c.parts_of_speech,
                                           key=lambda p: (p["subject"], p["position"]))],
        "dictionary_meaning": [(d["subject"], d["position"], d["source"], d["entry"], d["sense"],
                                d["lookup"], d["gloss"], d["gloss_type"], d["normalized"],
                                d["sense_tags"])
                               for d in sorted(c.dictionary_meanings,
                                               key=lambda d: (d["subject"], d["position"]))],
        "embedding_model": [(e["key"], canonical_json(e["recipe"]),
                             canonical_json(e["calibration"]))
                            for e in sorted(c.embedding_models, key=lambda e: e["key"])],
        "meaning_vector": [(v["model"], v["text"], v["vector"])
                           for v in sorted(c.meaning_vectors,
                                           key=lambda v: (v["model"], v["text"]))],
        "layout": [(g["subject"], g["position"], g["element"], g["path"], g["depth"],
                    canonical_json(g["strokes"]), _json_or_null(g["parts"]), g["original"])
                   for g in sorted(c.layout, key=lambda g: (g["subject"], g["position"]))],
        "stroke": [(r["subject"], r["stroke"], r["type"], r["path"], canonical_json(r["points"]))
                   for r in sorted(c.strokes, key=lambda r: (r["subject"], r["stroke"]))],
        "layout_element": [(e["element"], e["kanji"], e["radical"], e["in_kanji"],
                            e["in_kanji_top_level"])
                           for e in sorted(c.layout_elements, key=lambda e: e["element"])],
        "similar_part": [(p["a"], p["b"], canonical_json(p["evidence"]),
                          canonical_json(p["sources"]))
                         for p in sorted(c.similar_parts, key=lambda p: (p["a"], p["b"]))],
        "atlas_map": [(m["map"], canonical_json(m["recipe"]))
                      for m in sorted(c.atlas_maps, key=lambda m: m["map"])],
        "atlas_level": [(v["map"], v["level"], v["name"], v["regions"], v["description"])
                        for v in sorted(c.atlas_levels, key=lambda v: (v["map"], v["level"]))],
        "atlas_region": [(r["map"], r["level"], r["region"], r["parent"], r["name"],
                          float(r["x"]), float(r["y"]), float(r["radius"]), int(r["linked"]),
                          r["members"], r.get("pieces"))
                         for r in sorted(c.atlas_regions, key=lambda r: (r["map"], r["region"]))],
        "atlas_border": [(b["map"], b["level"], b["a"], b["b"], b["touching"])
                         for b in sorted(getattr(c, "atlas_borders", ()),
                                         key=lambda b: (b["map"], b["level"], b["a"], b["b"]))],
        "atlas_position": [(p["map"], p["subject"], float(p["x"]), float(p["y"]), p["placed"],
                            p.get("stale", 0), p.get("source_shift"), p.get("flagged", 0))
                           for p in sorted(c.atlas_positions,
                                           key=lambda p: (p["map"], p["subject"]))],
        "atlas_member": [(m["map"], m["subject"], m["region"])
                         for m in sorted(c.atlas_members,
                                         key=lambda m: (m["map"], m["subject"]))],
    }


def write(path, content):
    """Write the terrain file at `path` (replacing it atomically) and return its path."""
    path = Path(path)
    rows = _rows(content)
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA page_size = 4096")
        db.execute(f"PRAGMA user_version = {int(FORMAT_VERSION)}")
        db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        db.execute("PRAGMA foreign_keys = ON")  # a relation to a missing subject fails here
        with db:
            db.executescript(SCHEMA)
            for table in TABLES:
                if rows[table]:
                    marks = ",".join("?" * len(rows[table][0]))
                    db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows[table])
        tmp = path.with_name(path.name + ".tmp")
        if tmp.exists():
            tmp.unlink()
        db.execute("VACUUM INTO ?", (str(tmp),))
    finally:
        db.close()
    os.replace(tmp, path)
    return path


def open_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def dump(path):
    """The file's content as canonical text: every table in key order, the version pragmas
    first. Two files with the same dump hold the same terrain, whatever wrote them."""
    db = open_readonly(path)
    try:
        lines = [f"# user_version {db.execute('PRAGMA user_version').fetchone()[0]}",
                 f"# application_id {db.execute('PRAGMA application_id').fetchone()[0]}"]
        present = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in (t for t in TABLES if t in present):
            columns = [c[1] for c in db.execute(f"PRAGMA table_info({table})")]
            lines.append(f"# {table}: " + "\t".join(columns))
            for row in db.execute(f"SELECT * FROM {table} ORDER BY {ORDER[table]}"):
                lines.append("\t".join(_dump_value(v) for v in row))
        return "\n".join(lines) + "\n"
    finally:
        db.close()


def _dump_value(value):
    """A value as `dump` writes it. A vector (a BLOB) is written as its hash: two files whose
    dumps agree hold the same bytes, and the dump stays readable."""
    if value is None:
        return "\\N"
    if isinstance(value, bytes):
        return f"blob:{len(value)}:sha256:{hashlib.sha256(value).hexdigest()}"
    return str(value)


def _sql_literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)  # the shortest text that reads back as the same double
    if isinstance(value, bytes):
        return f"X'{value.hex()}'"
    return "'" + str(value).replace("'", "''") + "'"


def to_sql(content, header=()):
    """The same content as SQL text: the schema, then every row in the writer's order. This is
    the form the format fixture is committed in, so a consumer's test can load it anywhere."""
    rows = _rows(content)
    out = [f"-- {line}".rstrip() for line in header]
    out += [f"PRAGMA user_version = {int(FORMAT_VERSION)};",
            f"PRAGMA application_id = {APPLICATION_ID};",
            "BEGIN;", SCHEMA.strip()]
    for table in TABLES:
        for row in rows[table]:
            out.append(f"INSERT INTO {table} VALUES ("
                       + ", ".join(_sql_literal(v) for v in row) + ");")
    out.append("COMMIT;")
    return "\n".join(out) + "\n"
