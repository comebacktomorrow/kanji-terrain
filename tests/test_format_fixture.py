"""The committed format fixture is current, loads anywhere, and equals what the writer writes."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from terrain import relations as rel
from terrain import store
from tests import make_format_fixture


class FormatFixture(unittest.TestCase):
    def test_the_committed_fixture_is_current(self):
        committed = make_format_fixture.PATH.read_text(encoding="utf-8")
        self.assertEqual(committed, make_format_fixture.generate(),
                         "fixtures/terrain-format-fixture.sql is out of date. If the format "
                         "change is deliberate, run `python3 -m tests.make_format_fixture`, "
                         "review the diff, and bump FORMAT_VERSION if consumers must change.")

    def test_the_sql_and_the_writer_give_the_same_file(self):
        a = make_format_fixture.assembly()
        with tempfile.TemporaryDirectory() as tmp:
            loaded = Path(tmp) / "loaded.sqlite"
            db = sqlite3.connect(loaded)
            db.executescript(make_format_fixture.PATH.read_text(encoding="utf-8"))
            db.close()
            written = store.write(Path(tmp) / "written.sqlite", a)
            self.assertEqual(store.dump(loaded), store.dump(written))

    def test_it_holds_every_relation_type(self):
        text = make_format_fixture.PATH.read_text(encoding="utf-8")
        for rtype in rel.TYPES:
            self.assertIn(f"'{rtype}'", text)
        for found_by in ('["shared_stem"]', '["shared_stem","wiktionary"]',
                         '["curated","wiktionary"]', '["wiktionary"]',  # transitivity_pair
                         '["jmdict","wordnet"]', '["wordnet"]',  # same_word, antonym
                         '["kanjium_antonyms"]', '["kanjium_synonyms"]',
                         '["kanjidist_transport","kanjium_lookalikes","yencken_stroke_edit",'
                         '"yencken_yeh_li"]',
                         '["kanjidist_transport","yencken_flashcards","yencken_stroke_edit",'
                         '"yencken_yeh_li"]'):
            self.assertIn(f'"found_by":{found_by}', text)

    def test_it_holds_the_answer_lists_and_the_reading_agreement(self):
        text = make_format_fixture.PATH.read_text(encoding="utf-8")
        for row in ("INSERT INTO subject_reading VALUES (20440, 0, 'じょう', 'じょう', 1, 'onyomi', 1);",
                    "INSERT INTO subject_reading VALUES (20440, 1, 'うえ', 'うえ', 0, 'kunyomi', 0);",
                    "INSERT INTO subject_meaning VALUES (21750, 2, 'To Raise', "
                    "'auxiliary_whitelist', 1, 'to raise');",
                    "INSERT INTO part_of_speech VALUES (21750, 0, 'transitive_verb');"):
            self.assertIn(row, text)
        for agreement in ("same", "other", "unknown"):
            self.assertIn(f'"reading_agreement":"{agreement}"', text)

    def test_it_holds_the_kanji_facts(self):
        text = make_format_fixture.PATH.read_text(encoding="utf-8")
        self.assertIn("INSERT INTO kanji_info VALUES (20620, 2, 6, 178, 2, 8, '交', "
                      "'[\"kanjidic2\",\"kanjium_kanjidict\"]');", text)
        self.assertIn("INSERT INTO kanji_info VALUES (21070, NULL, NULL, NULL, NULL, NULL, NULL, "
                      "'[]');", text)

    def test_it_holds_the_alignment_cases(self):
        text = make_format_fixture.PATH.read_text(encoding="utf-8")
        self.assertIn("INSERT INTO word_reading VALUES (21810, 'おとな', 1, 'exact', "
                      "'[\"jukujikun\",\"kanji_group\"]'", text)
        self.assertIn("INSERT INTO alignment VALUES (22060, 'てがみ', 1, '紙', 'がみ', 'kanji', "
                      "20800, 'かみ', 'kunyomi', '[\"rendaku\"]');", text)
        self.assertIn("INSERT INTO word_reading VALUES (22350, 'かわいい', 0, NULL", text)

    def test_it_holds_the_dictionary_english_and_the_vectors(self):
        text = make_format_fixture.PATH.read_text(encoding="utf-8")
        for row in ("INSERT INTO dictionary_meaning VALUES (20440, 0, 'kanjidic2', NULL, NULL, "
                    "'character', 'above', NULL, 'above', NULL);",
                    "INSERT INTO dictionary_meaning VALUES (21770, 0, 'jmdict', '1352570', 1, "
                    "'word', 'to ascend', NULL, 'to ascend', '{\"pos\":[\"v5r\",\"vi\"]}');",
                    "INSERT INTO dictionary_meaning VALUES (22140, 0, 'jmdict', '1516750', 1, "
                    "'core', 'broadcasting', NULL, 'broadcasting', "
                    "'{\"pos\":[\"n\",\"vs\",\"vt\"]}');"):
            self.assertIn(row, text)
        self.assertIn("INSERT INTO embedding_model VALUES ('fixture-trigrams', ", text)
        for key in ("a_accepts_all_of_b_within_tolerance", "b_accepts_all_of_a_within_tolerance",
                    "a_accepts_b_meaning", "b_accepts_a_meaning"):
            self.assertIn(f'"{key}":', text)
        self.assertIn("INSERT INTO meaning_vector VALUES ('fixture-trigrams', 'above', X'", text)

    def test_it_is_marked_as_a_fixture(self):
        self.assertIn("FORMAT FIXTURE", make_format_fixture.PATH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
