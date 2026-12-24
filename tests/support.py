"""Helpers shared by the tests: a fixture cache shaped like the fork's, and where the real one is."""

import os
import sqlite3
from pathlib import Path

from tests.pbencode import encode_subject

REPO = Path(__file__).resolve().parent.parent
REAL_CACHE = Path(__file__).resolve().parent.parent.parent / "tsurukame" / "local-fixtures" / "local-cache.scrubbed.db"
# The real-data tests read the WaniKani API's cache where it exists (the API is the input,
# T5.1), else the scrubbed app cache. TERRAIN_REAL_INPUT=api:<dir> names the API cache
# (`bin/build --api` sets it); TERRAIN_REAL_INPUT=cache forces the app cache.
DEFAULT_API = REPO / "sources" / "wanikani-api"
REAL_INPUT = os.environ.get("TERRAIN_REAL_INPUT", "")
if REAL_INPUT.startswith("api:"):
    REAL_API = Path(REAL_INPUT[4:])
elif REAL_INPUT != "cache" and (DEFAULT_API / "subjects.json").is_file():
    REAL_API = DEFAULT_API
else:
    REAL_API = None
REAL_WHERE = REAL_API or REAL_CACHE


def real_available():
    return (REAL_API / "subjects.json").is_file() if REAL_API else REAL_CACHE.is_file()


def real_read():
    """The real subjects the real-data tests check: the fork's cache, or the API's."""
    from terrain import wanikani, wanikani_api
    return wanikani_api.read(REAL_API) if REAL_API else wanikani.read_cache(REAL_CACHE)

# A made-up value in the shape of a WaniKani token. A raw export keeps the real token in
# error_log; the fixture cache puts this there instead, so a test can prove it never leaks.
CANARY_TOKEN = "Token token=00000000-c0de-4bad-8bad-canary000000"

ROW_TYPES = {"radical": 1, "kanji": 2, "vocabulary": 3, "kana_vocabulary": 3}


def make_cache(path, subjects, extra=None, updated_after=None):
    """A SQLite file with the cache's subjects table, plus an error_log the builder must never
    read. `extra` maps a subject id to bytes appended to its message: fields the decoder does
    not read, standing in for WaniKani's prose. With `updated_after`, a `sync` table as the
    fork's, holding it as the subjects' watermark."""
    extra = extra or {}
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("CREATE TABLE subjects (id INTEGER PRIMARY KEY, japanese TEXT, "
                       "level INTEGER, type INTEGER, pb BLOB)")
            db.executemany("INSERT INTO subjects VALUES (?, ?, ?, ?, ?)", [
                (s.id, s.characters or "", s.level, ROW_TYPES[s.type],
                 encode_subject(s, extra.get(s.id, b""))) for s in subjects])
            if updated_after:
                db.execute("CREATE TABLE sync (assignments_updated_after TEXT, "
                           "study_materials_updated_after TEXT, subjects_updated_after TEXT, "
                           "voice_actors_updated_after TEXT)")
                db.execute("INSERT INTO sync VALUES ('a', 's', ?, 'v')", (updated_after,))
            db.execute("CREATE TABLE error_log (request_headers TEXT)")
            db.execute("INSERT INTO error_log VALUES (?)", (CANARY_TOKEN,))
    finally:
        db.close()
    return Path(path)
