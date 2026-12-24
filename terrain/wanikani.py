"""WaniKani subjects, read from the fork's local cache.

The `subjects` table is read, and one column of `sync`: `subjects_updated_after`, WaniKani's
watermark for those subjects (T5). A raw, unscrubbed export also holds the WaniKani token in
`error_log`, so nothing here opens any other table, and the builder is meant to be pointed at
the scrubbed copy (BRIEF.md §5).

**Deprecated as the build's input (T5.1).** The input is WaniKani's API (wanikani_api.py),
which keeps the parts of speech the fork drops. This reader stays for the hermetic tests, the
format fixture, and anyone without a token.

`subjects (id, japanese, level, type, pb)`: `type` is 1 radical, 2 kanji, 3 vocabulary, and `pb`
is a serialized `proto.Subject` from the fork's `proto/wanikani_api.proto`. Field numbers below
are that file's.
"""

import dataclasses
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from . import protowire as pw

# proto.Subject
SUBJECT_ID, SUBJECT_LEVEL, SUBJECT_JAPANESE = 1, 2, 5
SUBJECT_READINGS, SUBJECT_MEANINGS, SUBJECT_COMPONENTS = 6, 7, 8
SUBJECT_RADICAL, SUBJECT_KANJI, SUBJECT_VOCABULARY, SUBJECT_AMALGAMATIONS = 9, 10, 11, 12
# proto.Reading, proto.Meaning
READING_TEXT, READING_IS_PRIMARY, READING_TYPE = 1, 2, 3
MEANING_TEXT, MEANING_TYPE = 1, 3
# proto.Kanji. Field 10, `visually_similar_kanji`, is deliberately never read: it is not
# WaniKani's. The fork fills it from its bundled visually-similar-kanji.json, which merges the
# `similar_kanji/*.json` tables whose licence is unchecked (BRIEF.md §4).
KANJI_VISUALLY_SIMILAR_IDS = 11
# proto.Vocabulary
VOCABULARY_PARTS_OF_SPEECH = 4

READING_TYPES = {1: "onyomi", 2: "kunyomi", 3: "nanori"}
MEANING_TYPES = {0: "unknown", 1: "primary", 2: "secondary", 3: "auxiliary_whitelist",
                 4: "blacklist"}
PARTS_OF_SPEECH = {
    0: "unknown", 1: "noun", 2: "numeral", 3: "intransitive_verb", 4: "ichidan_verb",
    5: "transitive_verb", 6: "no_adjective", 7: "godan_verb", 8: "na_adjective",
    9: "i_adjective", 10: "suffix", 11: "adverb", 12: "suru_verb", 13: "prefix",
    14: "proper_noun", 15: "expression", 16: "adjective", 17: "interjection", 18: "counter",
    19: "pronoun", 20: "conjunction",
}
# The parts of speech the fork knows. WaniKani also uses some it does not ("verbal noun"...);
# the fork drops those, so a cache never has them, and the API reader keeps them (T5.1).
FORK_PARTS_OF_SPEECH = frozenset(p for p in PARTS_OF_SPEECH.values() if p != "unknown")
ROW_TYPES = {1: "radical", 2: "kanji", 3: "vocabulary"}
SUBTYPE_FIELDS = {SUBJECT_RADICAL: "radical", SUBJECT_KANJI: "kanji",
                  SUBJECT_VOCABULARY: "vocabulary"}

SUBJECT_TYPES = ("radical", "kanji", "vocabulary", "kana_vocabulary")


@dataclass(frozen=True)
class Reading:
    text: str
    primary: bool
    type: str | None  # onyomi | kunyomi | nanori; WaniKani types kanji readings only


@dataclass(frozen=True)
class Meaning:
    text: str
    type: str  # primary | secondary | auxiliary_whitelist | blacklist | unknown

    @property
    def accepted(self):
        # The fork's AnswerChecker accepts every meaning that is not blacklisted.
        return self.type != "blacklist"


@dataclass(frozen=True)
class Subject:
    id: int
    type: str  # one of SUBJECT_TYPES
    level: int
    characters: str | None  # None for a radical that is only an image
    readings: tuple = ()
    meanings: tuple = ()
    components: tuple = ()  # component_subject_ids, in WaniKani's order
    amalgamations: tuple = ()  # amalgamation_subject_ids (read, not used: see relations.py)
    visually_similar: tuple = ()  # visually_similar_kanji_ids, in WaniKani's order
    parts_of_speech: tuple = ()

    @property
    def is_vocabulary(self):
        return self.type in ("vocabulary", "kana_vocabulary")


def _enum_name(names, number):
    return names.get(number, f"unknown_{number}")


def _reading(buf):
    text, primary, rtype = None, False, None
    for number, wire, value in pw.fields(buf):
        if number == READING_TEXT:
            text = pw.text(number, wire, value)
        elif number == READING_IS_PRIMARY:
            primary = bool(pw.scalar(number, wire, value))
        elif number == READING_TYPE:
            rtype = READING_TYPES.get(pw.scalar(number, wire, value))
    if not text:
        raise pw.DecodeError("a reading with no text")
    return Reading(text, primary, rtype)


def _meaning(buf):
    text, mtype = None, "unknown"
    for number, wire, value in pw.fields(buf):
        if number == MEANING_TEXT:
            text = pw.text(number, wire, value)
        elif number == MEANING_TYPE:
            mtype = _enum_name(MEANING_TYPES, pw.scalar(number, wire, value))
    if not text:
        raise pw.DecodeError("a meaning with no text")
    return Meaning(text, mtype)


def decode_subject(pb):
    """Decode one serialized proto.Subject into a Subject.

    The type comes from which of the radical/kanji/vocabulary sub-messages is present;
    vocabulary with no readings is kana vocabulary (the .proto: readings "do not apply to
    radicals or kana vocabulary").
    """
    sid, level, characters = None, None, ""
    readings, meanings, components, amalgamations = [], [], [], []
    visually_similar, parts_of_speech = [], []
    subtypes = set()
    for number, wire, value in pw.fields(pb):
        if number == SUBJECT_ID:
            sid = pw.scalar(number, wire, value)
        elif number == SUBJECT_LEVEL:
            level = pw.scalar(number, wire, value)
        elif number == SUBJECT_JAPANESE:
            characters = pw.text(number, wire, value)
        elif number == SUBJECT_READINGS:
            readings.append(_reading(pw.message(number, wire, value)))
        elif number == SUBJECT_MEANINGS:
            meanings.append(_meaning(pw.message(number, wire, value)))
        elif number == SUBJECT_COMPONENTS:
            components += pw.varints(number, wire, value)
        elif number == SUBJECT_AMALGAMATIONS:
            amalgamations += pw.varints(number, wire, value)
        elif number in SUBTYPE_FIELDS:
            sub = pw.message(number, wire, value)
            subtypes.add(SUBTYPE_FIELDS[number])
            for n2, w2, v2 in pw.fields(sub):
                if number == SUBJECT_KANJI and n2 == KANJI_VISUALLY_SIMILAR_IDS:
                    visually_similar += pw.varints(n2, w2, v2)
                elif number == SUBJECT_VOCABULARY and n2 == VOCABULARY_PARTS_OF_SPEECH:
                    parts_of_speech += [_enum_name(PARTS_OF_SPEECH, p)
                                        for p in pw.varints(n2, w2, v2)]
    if sid is None or level is None:
        raise pw.DecodeError("a subject with no id or level")
    if len(subtypes) != 1:
        raise pw.DecodeError(f"subject {sid}: sub-messages {sorted(subtypes)}, expected one")
    stype = subtypes.pop()
    if stype == "vocabulary" and not readings:
        stype = "kana_vocabulary"
    return Subject(
        id=sid, type=stype, level=level, characters=characters or None,
        readings=tuple(readings), meanings=tuple(meanings), components=tuple(components),
        amalgamations=tuple(amalgamations), visually_similar=tuple(visually_similar),
        parts_of_speech=tuple(parts_of_speech),
    )


@dataclass(frozen=True)
class Read:
    """The subjects a build reads, from either input, and where they came from."""
    subjects: list
    rows: int
    content_sha256: str  # of the decoded subjects: the build's input, and its identity
    input: str = "cache"  # "cache" (the fork's) or "api" (wanikani_api.py)
    path: str | None = None  # the cache file, or the API cache's directory
    file_sha256: str | None = None  # of the whole cache file, for tracing which file it was
    updated_after: str | None = None  # WaniKani's watermark for these subjects; not identity
    levels_granted: int | None = None  # the account's subscription line; API only


def content_sha256(subjects):
    """The identity of what the build uses: every subject exactly as decoded, in id order.

    Prose (mnemonics, hints, context sentences) is never decoded, so WaniKani rewording a
    mnemonic changes nothing here, and neither does the rest of the cache (reviews,
    assignments), which changes with every sync. Anything the build reads, including the order
    of WaniKani's lists, does change it.
    """
    h = hashlib.sha256(b"kanji-terrain decoded wanikani subjects\n")
    for s in sorted(subjects, key=lambda s: s.id):
        h.update(json.dumps(dataclasses.asdict(s), ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")).encode("utf-8") + b"\n")
    return h.hexdigest()


def read_cache(path):
    """Read and decode every row of the cache's `subjects` table, and nothing else."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"no cache at {path}")
    uri = path.as_uri() + "?mode=ro&immutable=1"
    subjects = []
    db = sqlite3.connect(uri, uri=True)
    try:
        rows = db.execute("SELECT id, japanese, level, type, pb FROM subjects ORDER BY id")
        for sid, japanese, level, rtype, pb in rows:
            subject = decode_subject(pb)
            if (subject.id, subject.level, subject.characters) != (sid, level, japanese or None):
                raise pw.DecodeError(f"row {sid}: the columns disagree with the serialized pb")
            pb_type = "vocabulary" if subject.type == "kana_vocabulary" else subject.type
            if ROW_TYPES.get(rtype) != pb_type:
                raise pw.DecodeError(f"row {sid}: type column {rtype}, pb says {pb_type}")
            subjects.append(subject)
        updated_after = _subjects_updated_after(db)
    finally:
        db.close()
    file_hash = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            file_hash.update(chunk)
    return Read(subjects, len(subjects), content_sha256(subjects), input="cache",
                path=str(path), file_sha256=file_hash.hexdigest(), updated_after=updated_after)


def _subjects_updated_after(db):
    """The fork's watermark for its subjects, or None where the cache has no `sync` table."""
    try:
        row = db.execute("SELECT subjects_updated_after FROM sync").fetchone()
    except sqlite3.OperationalError:
        return None
    return row[0] or None if row else None
