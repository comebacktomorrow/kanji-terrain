"""The build end to end, on a fixture cache: determinism, provenance, privacy, the schema."""

import dataclasses
import hashlib
import json
from collections import defaultdict
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from terrain import FORMAT_VERSION, build, diff, embeddings, relations as rel, store, wanikani
from terrain.text import normalize_reading
from terrain.wanikani import Meaning, Reading, Subject
from tests import fixture_sources, fixture_subjects
from tests.pbencode import field_text
from tests.support import CANARY_TOKEN, make_cache

LISTED = build.load_curated()["pairs"]
T1_TYPES = {"has_component", "shared_component", "shared_kanji", "transitivity_pair",
            "visually_similar", "shared_reading", "shared_meaning", "anticipated_confusion"}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.cache = make_cache(root / "cache.db", fixture_subjects.everything())
        cls.path, cls.manifest = build.build(cls.cache, root / "one",
                                             inputs=fixture_sources.inputs())
        cls.again, _ = build.build(cls.cache, root / "two", inputs=fixture_sources.inputs())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def query(self, sql, *args):
        db = store.open_readonly(self.path)
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def test_a_rebuild_from_the_same_inputs_is_byte_identical(self):
        self.assertEqual(self.path.name, self.again.name)
        self.assertEqual(sha256(self.path), sha256(self.again))
        self.assertEqual(store.dump(self.path), store.dump(self.again))

    def test_the_file_is_named_by_its_version(self):
        [(version,)] = self.query("SELECT value FROM meta WHERE key = 'version'")
        self.assertEqual(self.path.name, f"terrain-{version}.sqlite")
        self.assertEqual(self.manifest["version"], version)
        self.assertEqual(self.manifest["sha256"], sha256(self.path))

    def test_the_file_carries_its_format_version(self):
        db = store.open_readonly(self.path)
        try:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], FORMAT_VERSION)
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0],
                             store.APPLICATION_ID)
        finally:
            db.close()
        [(value,)] = self.query("SELECT value FROM meta WHERE key = 'format_version'")
        self.assertEqual(value, str(FORMAT_VERSION))

    def test_every_source_is_named_with_version_hash_and_licence(self):
        rows = self.query("SELECT key, version, sha256, licence, licence_checked, "
                          "redistributable FROM source ORDER BY key")
        self.assertEqual([r[0] for r in rows],
                         sorted(["curated", "curated_parts", "wanikani", "atlas",
                                 *build.DATASETS]))
        for key, version, digest, licence, checked, _ in rows:
            self.assertEqual(len(digest), 64, key)
            self.assertTrue(version and licence and checked, key)
            if key in ("curated", "curated_parts", "wanikani"):  # ours name their content hash
                self.assertIn(digest[:12], version, key)
        # Everything but WaniKani's data, and the vectors and the atlas made from it, could be
        # redistributed, with its attribution.
        self.assertEqual({r[0] for r in rows if not r[5]},
                         {"wanikani", "meaning_vectors", "atlas"})
        manifest = {s["key"]: s for s in self.manifest["sources"]}
        self.assertEqual({k: (v["sha256"], v["licence"]) for k, v in manifest.items()},
                         {r[0]: (r[2], r[3]) for r in rows})
        self.assertEqual(manifest["wanikani"]["file_sha256"], sha256(self.cache))

    def test_file_and_manifest_say_it_is_private(self):
        self.assertTrue(self.manifest["private"])
        self.assertTrue(self.manifest["notice"].startswith("PRIVATE"))
        [(notice,)] = self.query("SELECT value FROM meta WHERE key = 'notice'")
        self.assertTrue(notice.startswith("PRIVATE"))

    def test_counts_in_the_manifest_match_the_file(self):
        for rtype, n in self.manifest["counts"]["relations"].items():
            [(count,)] = self.query("SELECT count(*) FROM relation WHERE type = ?", rtype)
            self.assertEqual(count, n, rtype)
        [(subjects,)] = self.query("SELECT count(*) FROM subject")
        self.assertEqual(subjects, sum(self.manifest["counts"]["subjects"].values()))

    def test_every_word_reading_is_in_the_file_and_its_segments_add_up(self):
        [(words,)] = self.query("SELECT count(*) FROM word_reading")
        expected = sum(len({r.text for r in s.readings}) for s in fixture_subjects.everything()
                       if s.type == "vocabulary")
        self.assertEqual(words, expected)
        joined = self.query(
            "SELECT s.characters, w.reading, group_concat(a.characters, ''), "
            "group_concat(a.kana, '') FROM word_reading w JOIN subject s ON s.id = w.subject "
            "JOIN (SELECT * FROM alignment ORDER BY subject, reading, position) a "
            "ON a.subject = w.subject AND a.reading = w.reading "
            "WHERE w.aligned = 1 GROUP BY w.subject, w.reading")
        for characters, reading, segment_characters, segment_kana in joined:
            self.assertEqual(segment_characters, characters.strip("〜"))
            self.assertEqual(segment_kana, normalize_reading(reading))  # segments are hiragana
        self.assertEqual(self.manifest["counts"]["word_readings"]["not_aligned"], 2)

    def test_meta_says_which_phases_were_built(self):
        self.assertEqual(self.query("SELECT value FROM meta WHERE key = 'phases'"),
                         [('["T1","T2","T3","T3a","T4a","T4a.1","T5","T6","T6.1","T7"]',)])

    def test_the_answer_lists_are_in_the_file(self):
        for table, n in self.manifest["counts"]["answer_lists"].items():
            [(rows,)] = self.query(f"SELECT count(*) FROM {table}")
            self.assertEqual(rows, n, table)
        self.assertEqual(self.query("SELECT reading, accepted FROM subject_reading "
                                    "WHERE subject = 20440 ORDER BY position LIMIT 2"),
                         [("じょう", 1), ("うえ", 0)])
        # The lookup the sink's X1 detector makes: who accepts "to raise", and who blacklists it.
        self.assertEqual(self.query("SELECT subject, accepted FROM subject_meaning "
                                    "WHERE normalized = 'to raise' ORDER BY subject"),
                         [(21750, 1), (21800, 0), (22470, 0), (22570, 1)])

    def test_the_dictionary_english_is_in_the_file(self):
        counts = self.manifest["counts"]["dictionary_meaning"]
        self.assertEqual(dict(self.query("SELECT lookup, count(*) FROM dictionary_meaning "
                                         "GROUP BY lookup")), counts)
        self.assertEqual(set(counts), {"character", "word", "core"})
        self.assertEqual(self.query("SELECT gloss FROM dictionary_meaning WHERE subject = 20440 "
                                    "ORDER BY position"), [("above",), ("up",)])

    def test_the_meaning_vectors_are_in_the_file(self):
        [(key, recipe)] = self.query("SELECT key, recipe FROM embedding_model")
        self.assertEqual((key, json.loads(recipe)["dimensions"]), ("fixture-trigrams", 16))
        texts = {t for (t,) in self.query("SELECT DISTINCT normalized FROM subject_meaning")}
        rows = self.query("SELECT model, text, length(vector) FROM meaning_vector")
        self.assertEqual({t for _, t, _ in rows}, texts)
        self.assertEqual({(m, n) for m, _, n in rows}, {("fixture-trigrams", 64)})
        self.assertEqual(self.manifest["counts"]["meaning_vectors"],
                         {"rows": len(rows), "models": ["fixture-trigrams"]})

    def test_every_coverage_flag_has_its_tolerant_companion(self):
        # T4a.1: the device accepts everything the exact flag says it does, and near misses too.
        rows = self.query("SELECT type, evidence FROM relation WHERE type IN "
                          "('shared_meaning', 'twin')")
        self.assertTrue(rows)
        for rtype, evidence in rows:
            e = json.loads(evidence)
            for side in ("a_accepts_all_of_b", "b_accepts_all_of_a"):
                self.assertLessEqual(e[side], e[side + "_within_tolerance"], (rtype, e))
        for (evidence,) in self.query("SELECT evidence FROM relation "
                                      "WHERE type = 'close_meaning'"):
            e = json.loads(evidence)
            self.assertIn(e["a_accepts_b_meaning"], (True, False))
            self.assertIn(e["b_accepts_a_meaning"], (True, False))

    def test_close_meanings_never_share_an_accepted_meaning(self):
        accepted = defaultdict(set)
        for sid, text in self.query("SELECT subject, normalized FROM subject_meaning "
                                    "WHERE accepted = 1"):
            accepted[sid].add(text)
        rows = self.query("SELECT a, b, evidence FROM relation WHERE type = 'close_meaning'")
        self.assertTrue(rows)
        for a, b, evidence in rows:
            e = json.loads(evidence)
            self.assertFalse(accepted[a] & accepted[b], (a, b))
            self.assertIn(e["a_meaning"], accepted[a])
            self.assertIn(e["b_meaning"], accepted[b])
            self.assertLessEqual(min(r for r in (e["a_ranks_b"], e["b_ranks_a"]) if r),
                                 embeddings.K)

    def test_hub_counts_are_in_the_subject_table(self):
        self.assertEqual(self.query("SELECT component_of_count FROM subject WHERE id = 20580"),
                         [(30,)])

    def test_the_neighbour_view_reads_both_ways(self):
        out = self.query("SELECT other, direction FROM neighbour "
                         "WHERE subject = 22470 AND type = 'anticipated_confusion'")
        back = self.query("SELECT other, direction FROM neighbour "
                          "WHERE subject = 22570 AND type = 'anticipated_confusion'")
        pair = self.query("SELECT subject, other, direction FROM neighbour "
                          "WHERE type = 'transitivity_pair' AND 22200 IN (subject, other)")
        self.assertIn((22570, "to"), out)
        self.assertIn((22470, "from"), back)
        self.assertEqual(sorted(pair), [(21930, 22200, "both"), (22200, 21930, "both")])

    def test_evidence_and_sources_are_json(self):
        keys = {k for (k,) in self.query("SELECT key FROM source")}
        for rtype, evidence, sources in self.query("SELECT type, evidence, sources FROM relation"):
            evidence, sources = json.loads(evidence), json.loads(sources)
            self.assertEqual(sources, sorted(set(sources)))
            self.assertIn("wanikani", sources)
            self.assertLessEqual(set(sources), keys)
            found_by = evidence.get("found_by", [])
            if rtype == "transitivity_pair":
                expected = {"wanikani"} | {f for f in found_by if f in ("curated", "wiktionary")}
                self.assertEqual(sources, sorted(expected))
            elif rtype in rel.TYPES and rtype not in T1_TYPES:
                # A T3 type found by several sources names each, and keeps its details there.
                self.assertLessEqual(set(found_by), set(sources), rtype)
                for f in found_by if rtype != "same_word" else ():
                    self.assertIn(f, evidence, rtype)
            else:
                self.assertEqual(sources, ["wanikani"], rtype)

    def test_the_listed_pair_is_in_the_file(self):
        self.assertEqual(self.query("SELECT sources FROM relation WHERE type = "
                                    "'transitivity_pair' AND a = 21820 AND b = 21830"),
                         [('["curated","wanikani","wiktionary"]',)])

    def test_the_token_in_error_log_goes_nowhere(self):
        manifest_path = self.path.with_name(self.path.name.replace(".sqlite", ".manifest.json"))
        for text in (self.path.read_bytes().decode("latin-1"),
                     manifest_path.read_text(encoding="utf-8"), store.dump(self.path)):
            self.assertNotIn(CANARY_TOKEN, text)
            self.assertNotIn("canary", text)


class ReadsOnlyTheSubjectsTable(unittest.TestCase):
    """The subjects table, and of `sync` only its subjects' watermark (T5.4)."""

    def reads(self, **cache_options):
        read_columns = []
        real_connect = sqlite3.connect

        def spying_connect(*args, **kwargs):
            db = real_connect(*args, **kwargs)

            def authorizer(action, table, column, database, trigger):
                if action == sqlite3.SQLITE_READ:
                    read_columns.append((table, column))
                return sqlite3.SQLITE_OK

            db.set_authorizer(authorizer)
            return db

        with tempfile.TemporaryDirectory() as tmp:
            cache = make_cache(Path(tmp) / "cache.db", fixture_subjects.core(), **cache_options)
            with mock.patch.object(wanikani.sqlite3, "connect", spying_connect):
                read = wanikani.read_cache(cache)
        self.assertTrue(read_columns, "the spy saw nothing, so it proves nothing")
        return read, read_columns

    def test_no_other_table_is_read(self):
        read, columns = self.reads(updated_after="2026-09-20T01:02:03.456789Z")
        self.assertEqual({t for t, _ in columns}, {"subjects", "sync"})
        self.assertEqual({c for t, c in columns if t == "sync"}, {"subjects_updated_after"})
        self.assertEqual(read.updated_after, "2026-09-20T01:02:03.456789Z")

    def test_a_cache_with_no_sync_table_has_no_watermark(self):
        read, columns = self.reads()
        self.assertEqual({t for t, _ in columns}, {"subjects"})
        self.assertIsNone(read.updated_after)


class Versions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, name, subjects, extra_sql=None, extra=None):
        cache = make_cache(self.root / f"{name}.db", subjects, extra)
        if extra_sql:
            db = sqlite3.connect(cache)
            with db:
                db.executescript(extra_sql)
            db.close()
        path, _ = build.build(cache, self.root / name, inputs=fixture_sources.inputs())
        return path

    def test_the_rest_of_the_cache_does_not_change_the_version(self):
        # Reviews and assignments change with every sync; the terrain must not.
        plain = self.build("plain", fixture_subjects.core())
        synced = self.build("synced", fixture_subjects.core(),
                            "CREATE TABLE assignments (id INTEGER, pb BLOB);"
                            "INSERT INTO assignments VALUES (1, x'00');")
        self.assertEqual(plain.name, synced.name)
        self.assertEqual(sha256(plain), sha256(synced))

    def test_prose_does_not_change_the_version(self):
        # A reworded mnemonic changes the bytes of a subject, but not a field the build reads.
        plain = self.build("plain", fixture_subjects.core())
        reworded = self.build("reworded", fixture_subjects.core(),
                              extra={656: field_text(99, "a reworded, synthetic mnemonic")})
        self.assertEqual(plain.name, reworded.name)
        self.assertEqual(sha256(plain), sha256(reworded))

    def table(self, report):
        """The diff's relation table: type -> [old, new, added, removed, changed, hubs only]."""
        rows = {}
        for line in report.splitlines():
            parts = line.split()
            if len(parts) == 7 and parts[0] in rel.TYPES and all(p.isdigit() for p in parts[1:]):
                rows[parts[0]] = [int(p) for p in parts[1:]]
        return rows

    def test_the_diff_shows_the_atlas_drift(self):
        # T7.2: the fixture atlas recorded one meaning subject's source differently (stale), and
        # the build places its two new subjects; the drift table says so, map by map.
        built = self.build("drift", fixture_subjects.core())
        report = diff.report(built, built)
        lines = {line.split()[0]: line.split() for line in report.splitlines()
                 if line.split() and line.split()[0] in ("meaning", "shape", "graph")
                 and len(line.split()) >= 5 and line.split()[1].isdigit()}
        subjects, placed, stale, flagged = (int(x) for x in lines["meaning"][1:5])
        self.assertEqual((placed, stale), (2, 1))
        self.assertEqual(int(lines["shape"][3]), 0)
        self.assertIn("atlas drift (atlas-fixture)", report)
        with store.open_readonly(built) as db:
            self.assertEqual(db.execute("SELECT sum(flagged) FROM atlas_position WHERE map = "
                                        "'meaning'").fetchone()[0], flagged)
            self.assertGreater(db.execute("SELECT count(*) FROM atlas_border").fetchone()[0], 0)

    def test_a_changed_meaning_changes_the_version_and_the_diff_shows_it(self):
        before = self.build("before", fixture_subjects.core())
        edited = [dataclasses.replace(s, meanings=tuple(m for m in s.meanings
                                                        if m.text != "To Raise"))
                  if s.id == 22470 else s for s in fixture_subjects.core()]
        after = self.build("after", edited)
        self.assertNotEqual(before.name, after.name)
        old = rel.derive(fixture_subjects.core(), LISTED, fixture_sources.WIKTIONARY_PAIRS)[0]
        new = rel.derive(edited, LISTED, fixture_sources.WIKTIONARY_PAIRS)[0]
        self.assertEqual({r.key for r in old} - {r.key for r in new},
                         {("anticipated_confusion", 22470, 21750),
                          ("anticipated_confusion", 22470, 22570)})
        report = diff.report(before, after)
        count = lambda rs: sum(1 for r in rs if r.type == "anticipated_confusion")
        self.assertEqual(self.table(report)["anticipated_confusion"],
                         [count(old), count(new), 0, 2, 0, 0])
        self.assertIn("subjects changed: 0", report)
        self.assertIn("sources:\n  wanikani:", report)

    def test_a_new_word_through_a_hub_is_one_addition_and_a_ripple_of_hub_counts(self):
        # WaniKani adds a word containing 外. The fixture's four 外 words each gain a
        # shared_kanji pair with it; every existing relation through 外 changes its hub count,
        # which the diff counts apart from real changes.
        core = fixture_subjects.core()
        words = [s.id for s in core if 20580 in s.components]
        new_word = Subject(id=99001, type="vocabulary", level=60, characters="外外",
                           readings=(Reading("ぞとぞと", True, None),),
                           meanings=(Meaning("Synthetic Word", "primary"),),
                           components=(20580,), parts_of_speech=("noun",))
        report = diff.report(self.build("before", core), self.build("after", core + [new_word]))
        rows = self.table(report)
        pairs = len(words) * (len(words) - 1) // 2
        self.assertEqual(rows["has_component"][2:], [1, 0, 0, len(words)])
        self.assertEqual(rows["shared_kanji"][2:], [len(words), 0, 0, pairs])
        for rtype, row in rows.items():
            if rtype not in ("has_component", "shared_kanji"):
                self.assertEqual(row[2:], [0, 0, 0, 0], rtype)
        self.assertIn("subjects added: 1  e.g. 99001 外外", report)
        self.assertIn("subjects changed: 1  e.g. 20580 外", report)

    def test_the_builder_is_an_input(self):
        read = wanikani.read_cache(make_cache(self.root / "c.db", fixture_subjects.core()))
        one = build.assemble(read, "c.db", builder={"version": "x", "sha256": "one"},
                             inputs=fixture_sources.inputs())
        two = build.assemble(read, "c.db", builder={"version": "x", "sha256": "two"},
                             inputs=fixture_sources.inputs())
        self.assertNotEqual(one.version, two.version)


class TheWriterRefusesBadRows(unittest.TestCase):
    def write(self, relations=(), words=(), segments=()):
        content = store.Content(meta={"k": "v"}, sources=[], subjects=fixture_subjects.core(),
                                component_of_count={}, relations=list(relations),
                                words=list(words), segments=list(segments))
        with tempfile.TemporaryDirectory() as tmp:
            store.write(Path(tmp) / "x.sqlite", content)

    def test_a_relation_to_a_missing_subject(self):
        bad = rel.Relation(1, 999999, "has_component", {"position": 0, "component_of_count": 1})
        with self.assertRaises(sqlite3.IntegrityError):
            self.write([bad])

    def test_a_symmetric_relation_stored_backwards(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.write([rel.Relation(20770, 20760, "shared_component", {"via": []})])

    def test_an_alignment_segment_without_its_word(self):
        segment = {"subject": 22060, "reading": "てがみ", "position": 0, "characters": "手",
                   "kana": "て", "kind": "kanji", "kanji": 20500, "base_reading": "て",
                   "reading_type": "kunyomi", "changes": []}
        with self.assertRaises(sqlite3.IntegrityError):
            self.write(segments=[segment])


class NoMeaningIsDropped(unittest.TestCase):
    def test_a_meaning_both_accepted_and_blacklisted_is_noted(self):
        subjects = [dataclasses.replace(s, meanings=s.meanings + (Meaning("To Raise",
                                                                          "blacklist"),))
                    if s.id == 22570 else s for s in fixture_subjects.core()]
        _, notes = rel.derive(subjects)
        self.assertIn("blacklist_also_accepted_by_same_subject", notes.as_dict())


if __name__ == "__main__":
    unittest.main()
