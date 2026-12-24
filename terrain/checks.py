"""Checks that are not part of a build.

check_decoder: terrain/protowire.py against protobuf's own parser, driven by the fork's .proto,
over every subject in the cache. Needs `protoc` and the `protobuf` Python package; the build
needs neither.

check_repository: BRIEF.md §9's last point, mechanically. No WaniKani prose, no token and no
downloaded dataset anywhere in the repository. Prose is found by comparing the repository's
text with every mnemonic, hint, explanation and context sentence in the cache, which is read
into memory for the comparison and never printed.
"""

import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from . import protowire as pw
from . import wanikani as wk

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "dist", "sources", "__pycache__", ".venv", "node_modules"}
SKIP_FILES = {".DS_Store"}  # macOS Finder's own, never committed (.gitignore)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
DATASET_NAMES = re.compile(r"jmdict|kanjidic|kradfile|radkfile|kanjivg|wordnet|kanjium|yencken",
                           re.I)
DATA_SUFFIXES = {".xml", ".gz", ".zip", ".json", ".csv", ".tsv", ".txt", ".sqlite", ".db",
                 ".svg"}
MAX_BYTES = 1_000_000


def _open_cache(path):
    path = Path(path).expanduser().resolve()
    return sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)


def _official(m):
    """A proto.Subject parsed by protobuf, reduced to what decode_subject produces."""
    stype = next(t for t in ("radical", "kanji", "vocabulary") if m.HasField(t))
    if stype == "vocabulary" and not m.readings:
        stype = "kana_vocabulary"
    return wk.Subject(
        id=m.id, type=stype, level=m.level, characters=m.japanese or None,
        readings=tuple(wk.Reading(r.reading, r.is_primary, wk.READING_TYPES.get(r.type))
                       for r in m.readings),
        meanings=tuple(wk.Meaning(x.meaning, wk.MEANING_TYPES.get(x.type, f"unknown_{x.type}"))
                       for x in m.meanings),
        components=tuple(m.component_subject_ids),
        amalgamations=tuple(m.amalgamation_subject_ids),
        visually_similar=tuple(m.kanji.visually_similar_kanji_ids) if stype == "kanji" else (),
        parts_of_speech=tuple(wk.PARTS_OF_SPEECH.get(p, f"unknown_{p}")
                              for p in m.vocabulary.parts_of_speech)
        if m.HasField("vocabulary") else (),
    )


def check_decoder(cache_path, proto_path):
    try:
        from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
    except ImportError:
        print("check-decoder needs the protobuf package (pip install protobuf)")
        return 2
    protoc = shutil.which("protoc")
    if not protoc:
        print("check-decoder needs protoc on the PATH")
        return 2
    proto = Path(proto_path).expanduser().resolve()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "wanikani_api.pb"
        subprocess.run([protoc, f"-I{proto.parent}", f"--descriptor_set_out={out}", proto.name],
                       check=True)
        files = descriptor_pb2.FileDescriptorSet.FromString(out.read_bytes())
    pool = descriptor_pool.DescriptorPool()
    for f in files.file:
        pool.Add(f)
    parse = message_factory.GetMessageClass(pool.FindMessageTypeByName("proto.Subject")).FromString
    total, differ = 0, []
    db = _open_cache(cache_path)
    try:
        for sid, pb in db.execute("SELECT id, pb FROM subjects ORDER BY id"):
            total += 1
            if _official(parse(pb)) != wk.decode_subject(pb):
                differ.append(sid)
    finally:
        db.close()
    print(f"{total} subjects: {total - len(differ)} decode exactly as protobuf's parser does, "
          f"{len(differ)} differ" + (f": {differ[:20]}" if differ else ""))
    return 1 if differ else 0


# Where WaniKani's prose lives in proto.Subject: sub-message field -> its prose fields.
PROSE_FIELDS = {
    wk.SUBJECT_RADICAL: {2: "radical mnemonic", 5: "radical deprecated mnemonic"},
    wk.SUBJECT_KANJI: {1: "meaning mnemonic", 2: "meaning hint", 3: "reading mnemonic",
                       4: "reading hint"},
    wk.SUBJECT_VOCABULARY: {1: "meaning explanation", 2: "reading explanation"},
}
VOCABULARY_SENTENCES, SENTENCE_JAPANESE, SENTENCE_ENGLISH = 3, 1, 2


def _prose(pb):
    """(field name, text, is_japanese) for each piece of WaniKani prose in one subject."""
    for number, wire, value in pw.fields(pb):
        for n2, w2, v2 in pw.fields(value) if number in PROSE_FIELDS else ():
            if n2 in PROSE_FIELDS[number]:
                yield PROSE_FIELDS[number][n2], pw.text(n2, w2, v2), False
            elif number == wk.SUBJECT_VOCABULARY and n2 == VOCABULARY_SENTENCES:
                for n3, w3, v3 in pw.fields(v2):
                    if n3 == SENTENCE_JAPANESE:
                        yield "context sentence", pw.text(n3, w3, v3), True
                    elif n3 == SENTENCE_ENGLISH:
                        yield "context sentence translation", pw.text(n3, w3, v3), False


def _normalize(text):
    text = re.sub(r"<[^<>]{1,40}>", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def repository_files(root=REPO):
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if name not in SKIP_FILES:
                yield Path(directory) / name


def check_repository(cache_path=None, root=REPO, english_window=32, japanese_window=10):
    """Print every finding; return 1 if there are any. With no cache, the prose part is skipped
    (and says so)."""
    findings, texts = [], {}
    for path in repository_files(root):
        rel = path.relative_to(root)
        size = path.stat().st_size
        if size > MAX_BYTES:
            findings.append(f"{rel}: {size} bytes; is it a downloaded dataset?")
        if DATASET_NAMES.search(path.name) and path.suffix.lower() in DATA_SUFFIXES:
            findings.append(f"{rel}: named like a public dataset; downloads stay in sources/")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append(f"{rel}: not UTF-8 text")
            continue
        texts[rel] = text
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in UUID.finditer(line):
                findings.append(f"{rel}:{lineno}: a UUID-shaped string ({match.group()[:4]}...); "
                                "a WaniKani token looks like this")

    cache = Path(cache_path).expanduser() if cache_path else None
    if cache and cache.is_file():
        windows = {}
        for rel, text in texts.items():
            norm = _normalize(text)
            for size in (english_window, japanese_window):
                for i in range(len(norm) - size + 1):
                    windows.setdefault(norm[i:i + size], rel)
        db = _open_cache(cache)
        pieces = 0
        try:
            for sid, pb in db.execute("SELECT id, pb FROM subjects ORDER BY id"):
                for field, text, japanese in _prose(pb):
                    pieces += 1
                    norm = _normalize(text)
                    size = japanese_window if japanese else english_window
                    step = 1 if japanese else size // 4
                    for i in range(0, max(len(norm) - size + 1, 0), step):
                        rel = windows.get(norm[i:i + size])
                        if rel:
                            findings.append(f"{rel}: shares {size} characters with the {field} "
                                            f"of subject {sid}")
                            break
        finally:
            db.close()
        print(f"compared {len(texts)} files with {pieces} pieces of WaniKani prose")
    else:
        print("no cache given: the prose comparison was skipped")
    for finding in findings:
        print(finding)
    print(f"{len(findings)} findings")
    return 1 if findings else 0
