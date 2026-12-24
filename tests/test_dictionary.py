"""T4a's dictionary English (terrain/dictionary.py), on the fixture and its JMdict excerpt."""

import unittest

from terrain import alignment, dictionary, jmdict
from terrain import relations as rel
from terrain.text import normalize_meaning
from terrain.wanikani import Meaning, Subject
from tests import fixture_sources, fixture_subjects

KANJI_UE, NOBORU, HAYAI_EARLY, HAYAI_FAST, HOUSOU_SURU, OTONA, AGERU = (
    20440, 21770, 21900, 22700, 22140, 21810, 21750)


class DictionaryEnglish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.subjects = fixture_subjects.everything()
        inputs = fixture_sources.inputs()
        cls.notes = rel.Notes()
        words, _ = alignment.align(cls.subjects, inputs.furigana, inputs.jmdict_tags, cls.notes)
        cls.rows = dictionary.rows(cls.subjects, words, inputs.wider.jmdict,
                                   inputs.wider.kanjidic2, cls.notes)

    def of(self, subject):
        return [r for r in self.rows if r["subject"] == subject]

    def test_a_kanji_has_kanjidic2s_meanings_in_order(self):
        self.assertEqual([(r["position"], r["source"], r["lookup"], r["entry"], r["gloss"])
                          for r in self.of(KANJI_UE)],
                         [(0, "kanjidic2", "character", None, "above"),
                          (1, "kanjidic2", "character", None, "up")])

    def test_a_sense_restricted_to_another_spelling_is_left_out(self):
        # 上る, 登る and 昇る share one JMdict entry; its fourth sense is 昇る's alone.
        rows = self.of(NOBORU)
        self.assertEqual(sorted({r["sense"] for r in rows}), [1, 2, 3, 5, 6, 7, 8])
        self.assertNotIn("to be promoted", [r["gloss"] for r in rows])
        self.assertEqual({(r["entry"], r["lookup"]) for r in rows}, {("1352570", "word")})

    def test_two_spellings_of_one_entry_get_what_is_theirs(self):
        # 早い and 速い share one entry; its second and third senses (early, premature) are 早い's.
        self.assertEqual(sorted({r["sense"] for r in self.of(HAYAI_EARLY)}), [1, 2, 3, 4, 5])
        self.assertEqual(sorted({r["sense"] for r in self.of(HAYAI_FAST)}), [1, 4, 5])
        self.assertIn("early", [r["gloss"] for r in self.of(HAYAI_EARLY)])
        self.assertNotIn("early", [r["gloss"] for r in self.of(HAYAI_FAST)])

    def test_a_word_found_through_its_kanji_gets_that_words_english_as_core(self):
        rows = self.of(HOUSOU_SURU)
        self.assertEqual([(r["lookup"], r["entry"], r["gloss"]) for r in rows],
                         [("core", "1516750", "broadcasting"), ("core", "1516750", "broadcast"),
                          ("core", "1516750", "program"), ("core", "1516750", "announcement")])
        self.assertEqual(rows[0]["sense_tags"], '{"pos":["n","vs","vt"]}')

    def test_glosses_are_normalized_by_the_meaning_rule(self):
        self.assertEqual([(r["gloss"], r["normalized"]) for r in self.of(OTONA)],
                         [("adult", "adult"), ("grown-up", "grown up")])
        for r in self.rows:
            self.assertEqual(r["normalized"], normalize_meaning(r["gloss"]))

    def test_radicals_have_none_and_a_word_without_glosses_is_noted(self):
        radicals = {s.id for s in self.subjects if s.type == "radical"}
        self.assertFalse([r for r in self.rows if r["subject"] in radicals])
        self.assertEqual(self.of(AGERU), [])  # the excerpt keeps no glosses for 上げる's entry
        self.assertIn([AGERU, "上げる"],
                      self.notes.as_dict()["word_without_jmdict_english"]["examples"])

    def test_positions_count_from_zero_per_subject(self):
        for sid in {r["subject"] for r in self.rows}:
            self.assertEqual([r["position"] for r in self.of(sid)],
                             list(range(len(self.of(sid)))))


class KanaWords(unittest.TestCase):
    """A word WaniKani writes in kana alone is looked up by its kana."""

    def word(self, id, kanji, kana, senses):
        return {"id": id, "kanji": [{"text": k, "tags": []} for k in kanji],
                "kana": [{"text": kana, "tags": [], "appliesToKanji": ["*"]}],
                "sense": [{"appliesToKanji": applies, "appliesToKana": ["*"],
                           "partOfSpeech": ["adj-na"],
                           "gloss": [{"lang": "eng", "type": None, "text": g} for g in glosses]}
                          for applies, glosses in senses]}

    def rows(self, words, characters="ぺこぺこ"):
        notes = rel.Notes()
        subject = Subject(id=1, type="kana_vocabulary", level=1, characters=characters,
                          meanings=(Meaning("Hungry", "primary"),))
        return dictionary.rows([subject], [], jmdict.Lexicon(words), {}, notes), notes

    def test_the_entry_written_in_kana_alone_is_preferred(self):
        rows, _ = self.rows([
            self.word("1", [], "ぺこぺこ", [(["*"], ["hungry", "starving"])]),
            self.word("2", ["凹凹"], "ぺこぺこ", [(["*"], ["dented"])])])
        self.assertEqual([(r["lookup"], r["entry"], r["gloss"]) for r in rows],
                         [("kana", "1", "hungry"), ("kana", "1", "starving")])

    def test_a_sense_restricted_to_a_spelling_is_not_the_kana_words(self):
        rows, _ = self.rows([self.word("2", ["凹凹"], "ぺこぺこ",
                                       [(["*"], ["dented"]), (["凹凹"], ["hollow"])])])
        self.assertEqual([r["gloss"] for r in rows], ["dented"])

    def test_else_the_entry_whose_reading_is_common_and_usually_written_in_kana(self):
        common = self.word("5", ["此の"], "この", [(["*"], ["this"])])
        common["kana"][0]["common"] = True
        common["sense"][0]["misc"] = ["uk"]
        rows, _ = self.rows([self.word("4", ["九"], "この", [(["*"], ["nine"])]), common],
                            characters="この")
        self.assertEqual([(r["entry"], r["gloss"]) for r in rows], [("5", "this")])

    def test_usually_written_in_kana_comes_before_written_in_kana_alone(self):
        # あの: the interjection (written in kana alone) and 彼の, "that" (usually in kana), are
        # both common; WaniKani's あの is 彼の.
        interjection = self.word("6", [], "あの", [(["*"], ["say"])])
        that = self.word("7", ["彼の"], "あの", [(["*"], ["that"])])
        for word in (interjection, that):
            word["kana"][0]["common"] = True
        that["sense"][0]["misc"] = ["uk"]
        rows, _ = self.rows([interjection, that], characters="あの")
        self.assertEqual([r["gloss"] for r in rows], ["that"])

    def test_a_kana_word_that_fits_several_entries_is_noted_not_guessed(self):
        rows, notes = self.rows([self.word("1", [], "ぺこぺこ", [(["*"], ["hungry"])]),
                                 self.word("3", [], "ぺこぺこ", [(["*"], ["obsequious"])])])
        self.assertEqual(rows, [])
        self.assertEqual(notes.as_dict()["kana_word_fits_several_entries"]["count"], 1)


if __name__ == "__main__":
    unittest.main()
