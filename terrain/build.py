"""One build: read WaniKani's subjects, derive the relations, write the file and its manifest.

The subjects come from WaniKani's API, by way of its private cache (wanikani_api.py, T5), or,
deprecated since T5.1, from the fork's cache (wanikani.py), which lacks the parts of speech the
fork drops. The build never touches the network.

The file is named by what went into it: the format version and a digest of the builder's
source and every source's content hash. The same inputs give the same name and the same
bytes. The manifest beside it also records when and where the build ran, which is the only
thing that differs between two identical builds.

WaniKani's subjects enter the name by what the build reads of them, not by where they came from
or when: the input, WaniKani's watermark and the account's levels are recorded in the file
(the `wanikani` source row's name, meta's `wanikani_updated_after` and
`wanikani_levels_granted`) without being part of the name (BRIEF.md T5.4). So a refresh that
changes nothing the build reads gives a file of the same name, which differs from the last only
in those values. The two inputs no longer read the same subjects (T5.1: the API's keep the
parts of speech the fork drops), so they give different names.
"""

import hashlib
import json
import platform
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import BUILDER_VERSION, FORMAT_VERSION, alignment, answers, relations as rel, sources
from . import store, text
from . import dictionary, embeddings, jmdict, kanji_sources, wanikani, wider, wiktionary, wordnet
from . import atlas, layout, wanikani_api

REPO = Path(__file__).resolve().parent.parent
DEFAULT_CACHE = str(REPO.parent / "tsurukame" / "local-fixtures" / "local-cache.scrubbed.db")  # the fork, beside this repo
DEFAULT_OUT = REPO / "dist"
CURATED_TRANSITIVITY = REPO / "curated" / "transitivity.json"
CURATED_PARTS = REPO / "curated" / "look_alike_parts.json"
PHASES = ["T1", "T2", "T3", "T3a", "T4a", "T4a.1", "T5", "T6", "T6.1", "T7"]

PRIVATE_NOTICE = (
    "PRIVATE. Derived from WaniKani's subject content, which is WaniKani's: fair use lets "
    "you learn with it on your own account, not redistribute it. Keep it on your own machines: "
    "never publish, share or commit it. kanji-terrain docs/SOURCES.md."
)

# SOURCES.md has what was checked, where, and the wording. Update both together.
WANIKANI_SOURCE = {
    "key": rel.WANIKANI,
    "name": "WaniKani subjects",
    "licence": "WaniKani's own, under copyright: its mnemonics, hints and relationships. "
               "API reference (Respecting Subscription Restrictions): using it to learn on "
               "your own is fair use; a tool other people use must not be for profit and must "
               "respect their subscription level. Terms of Service (2023-05-25) C.4: no "
               "copying any part of the Service without written permission. "
               "Not redistributable.",
    "licence_checked": "2026-09-24",
    "redistributable": False,
}

CURATED_SOURCE = {
    "key": rel.CURATED,
    "name": "kanji-terrain's reviewed list of transitivity pairs (curated/transitivity.json)",
    "licence": "Ours: written for this repository. It names words by their spelling.",
    "licence_checked": "not applicable",
    "redistributable": True,
}


@dataclass(frozen=True)
class Inputs:
    """Everything a build reads besides the cache, parsed, with each one's source record
    (a `source` row plus the `path` the manifest shows)."""
    curated: list  # the pairs of curated/transitivity.json
    wiktionary: list  # wiktionary.verb_pairs() of the pinned snapshot
    furigana: dict  # alignment.furigana_index() of JmdictFurigana
    jmdict_tags: dict  # alignment.jmdict_tag_index() of JMdict
    records: list
    wider: object  # wider.Sources: the T3 datasets
    embeddings: object  # embeddings.Embeddings: T4a's meaning vectors
    kanjivg: dict  # layout.parse(): T6's KanjiVG trees, by kanji
    look_alike_parts: list  # the pairs of curated/look_alike_parts.json (T6)
    atlas: object = None  # atlas.Atlas: T7's maps, as cut; None where the lock pins none
    kanjivg_strokes: dict = None  # layout.parse_strokes(): T6.1's strokes, by kanji; None, no rows


@dataclass(frozen=True)
class Assembly:
    """Everything the file holds (the fields store.write reads), and what the manifest adds."""
    version: str
    meta: dict
    sources: list
    subjects: list
    component_of_count: dict
    relations: list
    words: list
    segments: list
    kanji_info: list
    subject_readings: list
    subject_meanings: list
    parts_of_speech: list
    dictionary_meanings: list
    embedding_models: list
    meaning_vectors: list
    layout: list
    layout_elements: list
    similar_parts: list
    kanjivg_coverage: dict  # WaniKani kanji KanjiVG has, and has not (the manifest's)
    notes: object
    source_details: list  # the manifest's fuller record of each source
    atlas_maps: list = ()
    atlas_levels: list = ()
    atlas_regions: list = ()
    atlas_positions: list = ()
    atlas_members: list = ()
    atlas_counts: dict = None  # the manifest's: per map, what was copied, placed, left out
    atlas_borders: list = ()  # T7.2: which regions border which, as cut
    strokes: list = ()  # T6.1: every stroke of every WaniKani kanji, as KanjiVG draws it


def builder_sha256():
    """A hash of the builder's own source files, so the code is an input like any other."""
    h = hashlib.sha256(b"kanji-terrain builder\n")
    for path in sorted(Path(__file__).resolve().parent.glob("*.py")):
        body = path.read_bytes()
        h.update(path.name.encode() + b"\0" + len(body).to_bytes(8, "big") + body)
    return h.hexdigest()


def _home_relative(path):
    path = Path(path).expanduser().resolve()
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


CURATED_PARTS_SOURCE = {
    "key": layout.LISTED,
    "name": "kanji-terrain's reviewed list of look-alike parts (curated/look_alike_parts.json)",
    "licence": "Ours: written for this repository. It names parts as KanjiVG spells them.",
    "licence_checked": "not applicable",
    "redistributable": True,
}


def load_curated_parts(path=CURATED_PARTS):
    return json.loads(Path(path).read_text(encoding="utf-8"))["pairs"]


def curated_parts_record(pairs, path="curated/look_alike_parts.json"):
    digest = hashlib.sha256(store.canonical_json(pairs).encode()).hexdigest()
    count = f"{len(pairs)} pair{'' if len(pairs) == 1 else 's'} of parts"
    return dict(CURATED_PARTS_SOURCE, version=f"{count}, sha256 {digest[:12]}",
                sha256=digest, path=path)


def load_curated(path=CURATED_TRANSITIVITY):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def curated_record(pairs, path="curated/transitivity.json"):
    digest = hashlib.sha256(store.canonical_json(pairs).encode()).hexdigest()
    return dict(CURATED_SOURCE, version=f"{len(pairs)} transitivity pairs, sha256 {digest[:12]}",
                sha256=digest, path=path)


def locked_record(key, entry):
    """A source row for a dataset pinned in sources.lock.json."""
    return {"key": key, "name": entry["name"], "version": entry["version"],
            "sha256": entry["sha256"], "licence": entry["licence"],
            "licence_checked": entry["licence_checked"],
            "redistributable": entry["redistributable"], "path": f"sources/{entry['file']}"}


# The pinned datasets the build reads, by key in sources.lock.json.
DATASETS = ("jmdict", "jmdict_furigana", "wiktionary",  # T1, T2
            "kanjidic2", "wordnet", "kanjium_lookalikes", "kanjium_synonyms", "kanjium_antonyms",
            "kanjium_kanjidict", "kanjium_phonetics", "yencken_stroke_edit", "yencken_yeh_li",
            "yencken_flashcards", "kanjidist_transport",  # T3
            embeddings.SOURCE,  # T4a: made by a model run (neural/), pinned like the rest
            layout.SOURCE)  # T6: KanjiVG


def load_inputs():
    """The reviewed list and the pinned datasets, each checked against its hash."""
    pairs = load_curated()["pairs"]
    parts = load_curated_parts()
    lock = sources.load_lock()
    located = {key: sources.require(key, lock) for key in DATASETS}

    def text(key):
        return located[key][0].read_text(encoding="utf-8-sig")

    lexicon = jmdict.load(located["jmdict"][0])
    # T7's atlas is cut from a built terrain file (atlas/README.md), so the very first build has
    # none to read: without an entry in the lock, the atlas tables are left empty.
    cut, cut_record = None, []
    if atlas.SOURCE in lock["sources"]:
        path, entry = sources.require(atlas.SOURCE, lock)
        cut, cut_record = atlas.load(path), [locked_record(atlas.SOURCE, entry)]
    return Inputs(
        curated=pairs,
        wiktionary=wiktionary.verb_pairs(json.loads(text("wiktionary"))),
        furigana=alignment.load_furigana(located["jmdict_furigana"][0]),
        jmdict_tags=lexicon.tags,
        records=[curated_record(pairs), curated_parts_record(parts)] + [locked_record(key, entry)
                                           for key, (_, entry) in sorted(located.items())]
                + cut_record,
        wider=wider.Sources(
            jmdict=lexicon,
            wordnet=wordnet.load(located["wordnet"][0]),
            kanjidic2=kanji_sources.load_kanjidic2(located["kanjidic2"][0]),
            kanjium_lookalikes=kanji_sources.kanjium_groups(text("kanjium_lookalikes")),
            kanjium_synonyms=kanji_sources.kanjium_groups(text("kanjium_synonyms")),
            kanjium_antonyms=kanji_sources.kanjium_groups(text("kanjium_antonyms")),
            kanjium_phonetic_of=kanji_sources.kanjium_phonetic_of(text("kanjium_kanjidict")),
            kanjium_phonetics=kanji_sources.kanjium_phonetics(text("kanjium_phonetics")),
            yencken_stroke_edit=kanji_sources.nearest(text("yencken_stroke_edit")),
            yencken_yeh_li=kanji_sources.nearest(text("yencken_yeh_li")),
            yencken_flashcards=kanji_sources.flashcards(text("yencken_flashcards")),
            kanjidist_transport=kanji_sources.kanjidist(text("kanjidist_transport")),
        ),
        embeddings=embeddings.load(located[embeddings.SOURCE][0]),
        kanjivg=layout.load(located[layout.SOURCE][0]),
        kanjivg_strokes=layout.load_strokes(located[layout.SOURCE][0]),
        look_alike_parts=parts,
        atlas=cut,
    )


INPUT_NAMES = {"cache": "WaniKani subjects, from the tsurukame cache's subjects table",
               "api": "WaniKani subjects, from WaniKani's API"}


def wanikani_record(read, where):
    """The `source` row of WaniKani's subjects, and the manifest's fuller record of it. Its
    identity is the decoded subjects alone: the watermark, the account's levels and the input
    are recorded beside it, not in it."""
    record = dict(WANIKANI_SOURCE, name=INPUT_NAMES[read.input],
                  version=f"{read.rows} subjects, sha256 {read.content_sha256[:12]}",
                  sha256=read.content_sha256, path=_home_relative(where), rows=read.rows,
                  input=read.input, updated_after=read.updated_after)
    if read.file_sha256:
        record["file_sha256"] = read.file_sha256
    if read.levels_granted is not None:
        record["levels_granted"] = read.levels_granted
    return record


def assemble(read, where, builder=None, notice=PRIVATE_NOTICE, inputs=None):
    """Everything the file will hold, from one read of WaniKani's subjects (`where` is the
    path the manifest shows for it) and the other inputs. `builder` overrides the builder's
    identity; only the format fixture does that, so that it changes only with the format or its
    own subjects. Tests pass their own `inputs`."""
    builder = builder or {"version": BUILDER_VERSION, "sha256": builder_sha256()}
    inputs = inputs or load_inputs()
    wk = wanikani_record(read, where)
    records = sorted(inputs.records + [wk], key=lambda r: r["key"])
    identity = {
        "format_version": FORMAT_VERSION,
        "builder_sha256": builder["sha256"],
        "sources": {r["key"]: r["sha256"] for r in records},
    }
    digest = hashlib.sha256(store.canonical_json(identity).encode()).hexdigest()
    version = f"v{FORMAT_VERSION}-{digest[:12]}"

    notes = rel.Notes()
    words, segments = alignment.align(read.subjects, inputs.furigana, inputs.jmdict_tags, notes)
    wider_relations, kanji_info = wider.derive(read.subjects, words, segments, inputs.wider,
                                               notes)
    close = embeddings.close_meanings(read.subjects, inputs.embeddings, notes)
    # T6's look-alike parts start from the whole-character look-alikes: WaniKani's own list
    # (derived here as rel.derive derives it) and T3's shape_neighbour.
    look_alike = rel.visually_similar(rel.Index(read.subjects, rel.Notes())) + [
        r for r in wider_relations if r.type == "shape_neighbour"]
    parts = layout.derive(read.subjects, inputs.kanjivg, look_alike, notes,
                          inputs.look_alike_parts)
    relations, notes = rel.derive(read.subjects, inputs.curated, inputs.wiktionary, notes=notes,
                                  extra=wider_relations + close + parts.relations)
    relations = alignment.reading_agreement(relations, segments)
    # T7: the atlas as cut, and a place for every subject new since the cut.
    maps = atlas.place(inputs.atlas, read.subjects, relations, inputs.embeddings, notes)
    subject_readings, subject_meanings, parts_of_speech = answers.rows(read.subjects)
    dictionary_meanings = dictionary.rows(read.subjects, words, inputs.wider.jmdict,
                                          inputs.wider.kanjidic2, notes)
    meaning_vectors = embeddings.vector_rows(subject_meanings, inputs.embeddings, notes)
    component_of_count = Counter(r.b for r in relations if r.type == "has_component")
    meta = {
        "format_version": str(FORMAT_VERSION),
        "version": version,
        "phases": store.canonical_json(PHASES),
        "builder_version": builder["version"],
        "builder_sha256": builder["sha256"],
        "meaning_rule": text.MEANING_RULE,
        "relation_types": store.canonical_json(
            {t: {"dimension": d, "directed": directed} for t, (d, directed) in rel.TYPES.items()}),
        "notice": notice,
    }
    # T5: what the sink asks WaniKani about ("what has changed since?"), and the subscription
    # line the subjects were cut at. Neither is identity: the subjects are.
    if read.updated_after:
        meta["wanikani_updated_after"] = read.updated_after
    if read.levels_granted is not None:
        meta["wanikani_levels_granted"] = str(read.levels_granted)
    if inputs.atlas is not None:
        meta["atlas_version"] = inputs.atlas.version
    return Assembly(version, meta, records, read.subjects, dict(component_of_count), relations,
                    words, segments, kanji_info, subject_readings, subject_meanings,
                    parts_of_speech, dictionary_meanings, embeddings.model_rows(inputs.embeddings),
                    meaning_vectors, parts.layout, parts.elements, parts.similar_parts,
                    {"covered": len(parts.covered), "not_covered": len(parts.not_covered)},
                    notes, records, maps.maps, maps.levels, maps.regions, maps.positions,
                    maps.members,
                    {"version": inputs.atlas.version if inputs.atlas else None,
                     "maps": maps.counts},
                    atlas_borders=maps.borders,
                    strokes=layout.stroke_rows(read.subjects, inputs.kanjivg_strokes or {}, notes))


def _hubs(assembly, limit=12):
    by_id = {s.id: s for s in assembly.subjects}

    def top(kind):
        found = sorted((-n, sid) for sid, n in assembly.component_of_count.items()
                       if by_id[sid].type == kind)
        return [[sid, by_id[sid].characters, -n] for n, sid in found[:limit]]

    readings = {}
    for r in assembly.relations:
        if r.type == "shared_reading":
            for v in r.evidence["via"]:
                readings[v["reading"]] = v["group_size"]
    return {
        "kanji_by_words_containing_it": top("kanji"),
        "radicals_by_kanji_containing_it": top("radical"),
        "readings_by_subjects_sharing_it": sorted(readings.items(),
                                                  key=lambda kv: (-kv[1], kv[0]))[:limit],
    }


def manifest(assembly, path, built_at):
    body = Path(path).read_bytes()
    with_dictionary = {d["subject"] for d in assembly.dictionary_meanings}
    return {
        "file": Path(path).name,
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "version": assembly.version,
        "format_version": FORMAT_VERSION,
        "phases": PHASES,
        "builder": {"version": assembly.meta["builder_version"],
                    "sha256": assembly.meta["builder_sha256"]},
        "built_at": built_at,
        "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version},
        "private": True,
        "notice": assembly.meta["notice"],
        "sources": assembly.source_details,
        "counts": {
            "subjects": dict(sorted(Counter(s.type for s in assembly.subjects).items())),
            "relations": dict(sorted(Counter(r.type for r in assembly.relations).items())),
            "word_readings": dict(sorted(Counter(
                w["method"] or "not_aligned" for w in assembly.words).items())),
            "alignment_segments": dict(sorted(Counter(
                a["kind"] for a in assembly.segments).items())),
            "kanji_info": {"rows": len(assembly.kanji_info),
                           "in_kanjidic2": sum(1 for k in assembly.kanji_info
                                               if "kanjidic2" in k["sources"]),
                           "with_phonetic": sum(1 for k in assembly.kanji_info
                                                if k["phonetic"])},
            "answer_lists": {"subject_reading": len(assembly.subject_readings),
                             "subject_meaning": len(assembly.subject_meanings),
                             "part_of_speech": len(assembly.parts_of_speech)},
            "shared_kanji_reading_agreement": dict(sorted(Counter(
                v["reading_agreement"] for r in assembly.relations if r.type == "shared_kanji"
                for v in r.evidence["via"]).items())),
            "dictionary_meaning": dict(sorted(Counter(
                d["lookup"] for d in assembly.dictionary_meanings).items())),
            "dictionary_meaning_subjects": dict(sorted(Counter(
                s.type for s in assembly.subjects if s.id in with_dictionary).items())),
            "meaning_vectors": {"rows": len(assembly.meaning_vectors),
                                "models": [e["key"] for e in assembly.embedding_models]},
            "layout": {"rows": len(assembly.layout),
                       "kanji_in_kanjivg": assembly.kanjivg_coverage["covered"],
                       "kanji_not_in_kanjivg": assembly.kanjivg_coverage["not_covered"],
                       "kanji_with_parts": len({r["subject"] for r in assembly.layout}),
                       "elements": len(assembly.layout_elements),
                       "similar_parts": len(assembly.similar_parts)},
            "strokes": {"rows": len(assembly.strokes),
                        "kanji": len({r["subject"] for r in assembly.strokes})},
            "atlas": assembly.atlas_counts,
        },
        "hubs": _hubs(assembly),
        "notes": assembly.notes.as_dict(),
    }


def build(cache_path=DEFAULT_CACHE, out_dir=DEFAULT_OUT, inputs=None, api=None):
    """Build dist/terrain-<version>.sqlite and its manifest, from the fork's cache, or with
    `api` (a directory) from the API's cache. Returns (file path, manifest)."""
    if api:
        where = Path(api).expanduser()
        read = wanikani_api.read(where)
    else:
        where = Path(cache_path).expanduser()
        read = wanikani.read_cache(where)
    assembly = assemble(read, where, inputs=inputs)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"terrain-{assembly.version}.sqlite"
    store.write(path, assembly)
    built_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    record = manifest(assembly, path, built_at)
    manifest_path = out_dir / f"terrain-{assembly.version}.manifest.json"
    manifest_path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True)
                             + "\n", encoding="utf-8")
    return path, record
