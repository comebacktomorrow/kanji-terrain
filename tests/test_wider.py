"""T3: relations from sources beyond WaniKani. The rules on small made-up inputs, and the facts
on the fixture (tests/fixture_subjects.py, with the excerpts of tests/fixture_wider.py)."""

import unittest

from terrain import alignment, jmdict, kanji_sources, wider, wordnet
from terrain import relations as rel
from terrain.wanikani import Meaning, Reading, Subject
from tests import fixture_sources, fixture_subjects

KANJI = {"上": 20440, "下": 20450, "挙": 21410, "早": 20600, "速": 20910, "交": 20620, "校": 20780,
         "未": 20760, "末": 20770, "二": 20410, "三": 20430, "々": 21070}
AGERU, AGARU, SAGERU, SAGARU, KUDARU = 21750, 21760, 21800, 21790, 22940
KYO_AGERU, KYO_AGARU, HAYAI, HAYAI_FAST, AI, AISURU = 22570, 22470, 21900, 22700, 22340, 22740


def word(id, characters, readings, pos=("noun",)):
    return Subject(id=id, type="vocabulary", level=1, characters=characters,
                   readings=tuple(Reading(r, True, None) for r in readings),
                   meanings=(Meaning("Example", "primary"),), parts_of_speech=tuple(pos))


def lmf(*entries, synsets=""):
    """A tiny WN-LMF file: entries as (id, lemma, pos, other spellings, readings, synsets)."""
    body = ""
    for eid, lemma, pos, spellings, readings, senses in entries:
        body += (f'<LexicalEntry id="{eid}"><Lemma writtenForm="{lemma}" partOfSpeech="{pos}"/>'
                 + "".join(f'<Form writtenForm="{s}"/>' for s in spellings)
                 + "".join(f'<Form writtenForm="{r}" script="hira"/>' for r in readings)
                 + "".join(f'<Sense synset="{s}"/>' for s in senses) + "</LexicalEntry>")
    return f"<LexicalResource><Lexicon>{body}{synsets}</Lexicon></LexicalResource>".encode()


class OnTheFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subjects = fixture_subjects.core()
        inputs = fixture_sources.inputs()
        cls.notes = rel.Notes()
        words, segments = alignment.align(subjects, inputs.furigana, inputs.jmdict_tags,
                                          cls.notes)
        cls.relations, cls.kanji_info = wider.derive(subjects, words, segments, inputs.wider,
                                                     cls.notes)
        cls.index = {r.key: r for r in cls.relations}
        cls.types = {s.id: s.type for s in subjects}

    def get(self, rtype, x, y):
        return self.index.get((rtype, min(x, y), max(x, y)))

    def test_one_word_spelled_two_ways(self):
        r = self.get("same_word", HAYAI, HAYAI_FAST)  # 早い, 速い
        self.assertEqual(r.evidence["found_by"], ["jmdict", "wordnet"])
        self.assertEqual(r.evidence["jmdict"], {"entries": ["1404975"]})
        self.assertEqual(r.evidence["readings"], [{"reading": "はやい", "swaps": [
            {"kana": "はや", "a": {"characters": "早", "kanji": KANJI["早"]},
             "b": {"characters": "速", "kanji": KANJI["速"]}}]}])
        self.assertEqual(r.sources, ("jmdict", "jmdict_furigana", "wanikani", "wordnet"))

    def test_only_wordnet_still_calls_ageru_one_word(self):
        # JMdict has split 上げる, 挙げる and 揚げる into entries of their own; wnja keeps them
        # as one word's spellings.
        self.assertEqual(self.get("same_word", AGERU, KYO_AGERU).evidence["found_by"],
                         ["wordnet"])
        self.assertEqual(self.get("same_word", AGARU, KYO_AGARU).evidence["found_by"],
                         ["wordnet"])

    def test_the_kanji_those_spellings_swap(self):
        r = self.get("alternative_kanji", KANJI["上"], KANJI["挙"])
        self.assertEqual([(v["a"], v["b"], v["kana"]) for v in r.evidence["via"]],
                         [(AGERU, KYO_AGERU, "あ"), (AGARU, KYO_AGARU, "あ")])
        self.assertEqual(self.get("alternative_kanji", KANJI["早"], KANJI["速"])
                         .evidence["via"][0]["found_by"], ["jmdict", "wordnet"])

    def test_jmdict_see_also(self):
        cites = self.get("see_also", AGERU, KYO_AGERU).evidence["citations"]
        self.assertEqual(cites[0], {"from": AGERU, "to": KYO_AGERU, "entry": "1352320",
                                    "sense": 1, "to_entry": "2864818", "to_sense": 9})

    def test_part_of_speech_pair(self):
        r = self.get("part_of_speech_pair", AI, AISURU)
        self.assertEqual((r.a, r.b, r.evidence["ending"]), (AI, AISURU, "する"))
        self.assertTrue(r.directed)

    def test_antonyms_from_each_source(self):
        r = self.get("antonym", AGERU, SAGERU)
        self.assertEqual(r.evidence["found_by"], ["jmdict", "wordnet"])
        self.assertEqual(r.evidence["jmdict"]["citations"][0]["to_entry"], "1184170")
        kanji = self.get("antonym", KANJI["上"], KANJI["下"])
        self.assertEqual(kanji.evidence, {"found_by": ["kanjium_antonyms"],
                                          "kanjium_antonyms": {"listed_by": [20440, 20450]}})

    def test_near_synonyms(self):
        self.assertEqual(self.get("near_synonym", KANJI["早"], KANJI["速"]).evidence,
                         {"found_by": ["kanjium_synonyms"],
                          "kanjium_synonyms": {"listed_by": [20600, 20910]}})
        wn = self.get("near_synonym", SAGARU, KUDARU).evidence["wordnet"]
        self.assertEqual((wn["a_senses"], wn["b_senses"]), (10, 8))
        self.assertEqual({s["group_size"] for s in wn["shared"]}, {2})

    def test_words_wordnet_calls_one_are_not_its_near_synonyms(self):
        self.assertIsNone(self.get("near_synonym", AGERU, KYO_AGERU))
        self.assertEqual(self.notes.as_dict()["wordnet_pair_is_one_entry"]["count"], 3)

    def test_shape_neighbours(self):
        r = self.get("shape_neighbour", KANJI["未"], KANJI["末"])
        self.assertEqual(r.evidence["found_by"], ["kanjidist_transport", "kanjium_lookalikes",
                                                  "yencken_stroke_edit", "yencken_yeh_li"])
        # The same stroke sequence: Yencken's similarity 1, each the other's nearest.
        self.assertEqual(r.evidence["yencken_stroke_edit"],
                         {"similarity": 1.0, "a_ranks_b": 1, "b_ranks_a": 1})
        self.assertEqual(r.evidence["kanjidist_transport"],
                         {"distance": 0.0273, "a_ranks_b": 2, "b_ranks_a": 1})
        cards = self.get("shape_neighbour", KANJI["二"], KANJI["三"]).evidence
        self.assertEqual(cards["yencken_flashcards"], {"cards": [4, 9], "listed_by": [20410, 20430]})

    def test_phonetic_series(self):
        self.assertEqual(self.get("phonetic_series", KANJI["交"], KANJI["校"]).evidence, {
            "phonetic": "交", "phonetic_readings": ["こう"], "phonetic_kind": "single_reading",
            "group_size": 2, "shared_onyomi": ["こう"]})

    def test_kanji_info(self):
        rows = {k["subject"]: k for k in self.kanji_info}
        self.assertEqual(rows[20440], {"subject": 20440, "grade": 1, "strokes": 3, "frequency": 35,
                                     "jlpt": 4, "radical": 1, "phonetic": None,
                                     "sources": ["kanjidic2"]})
        self.assertEqual(rows[KANJI["交"]]["phonetic"], "交")
        # 々 is a WaniKani kanji and no kanji of KANJIDIC2's: a row with nothing known.
        self.assertEqual(rows[21070]["sources"], [])
        self.assertIn([21070, "々"], self.notes.as_dict()["kanji_not_in_kanjidic2"]["examples"])

    def test_each_type_joins_the_right_kinds_of_subject(self):
        words = {"vocabulary", "kana_vocabulary"}
        for r in self.relations:
            kinds = {self.types[r.a], self.types[r.b]}
            if r.type in ("same_word", "see_also", "part_of_speech_pair"):
                self.assertLessEqual(kinds, words, r.key)
            elif r.type in ("alternative_kanji", "shape_neighbour", "phonetic_series"):
                self.assertEqual(kinds, {"kanji"}, r.key)
            else:  # antonym, near_synonym: two kanji or two words
                self.assertTrue(kinds == {"kanji"} or kinds <= words, r.key)

    def test_what_names_something_wanikani_does_not_teach_is_counted(self):
        notes = self.notes.as_dict()
        for kind in ("kanjium_synonyms_outside_wanikani", "kanjidist_transport_outside_wanikani",
                     "yencken_stroke_edit_outside_wanikani"):
            self.assertGreater(notes[kind]["count"], 0, kind)


class Rules(unittest.TestCase):
    def test_a_homograph_wnja_merged_is_not_one_word(self):
        # wnja keeps 下 (した) and 元 (もと) in one entry. They share no reading.
        wn = wordnet.parse(lmf(("e1", "下", "n", ["元"], ["した", "もと"], ["s1", "s2"])))
        shita, moto = word(1, "下", ["した"]), word(2, "元", ["もと"])
        notes = rel.Notes()
        matches = wider.wordnet_matches([shita, moto], wn, notes)
        same, _ = wider.same_words([], [], [shita, moto], wn, matches, notes)
        self.assertEqual(same, [])
        near, _ = wider.wordnet_evidence(wn, matches, set(), notes)
        self.assertEqual(near, {})

    def test_wordnet_matches_by_spelling_and_reading_never_spelling_alone(self):
        wn = wordnet.parse(lmf(("e1", "降りる", "v", ["下りる"], ["おりる"], ["s1"]),
                               ("e2", "放送", "v", [], ["ほうそう"], ["s2"]),
                               ("e3", "生", "n", [], ["せい"], ["s3"])))
        self.assertEqual(wordnet.match(wn, word(1, "下りる", ["おりる"], ["ichidan_verb"])),
                         ("spelling_and_reading", ("e1",)))
        self.assertEqual(wordnet.match(wn, word(2, "放送する", ["ほうそうする"], ["suru_verb"])),
                         ("suru_verb", ("e2",)))
        self.assertEqual(wordnet.match(wn, word(3, "生", ["なま"])), (None, ()))
        # The parts of speech must agree: a noun is not matched to a verb's entry.
        self.assertEqual(wordnet.match(wn, word(4, "下りる", ["おりる"], ["noun"])), (None, ()))

    def test_a_cross_reference_is_followed_only_to_one_entry(self):
        lexicon = jmdict.Lexicon([
            {"id": "1", "kanji": [{"text": "男", "tags": []}],
             "kana": [{"text": "おとこ", "tags": [], "appliesToKanji": ["*"]}]},
            {"id": "2", "kanji": [{"text": "男", "tags": []}],
             "kana": [{"text": "だん", "tags": [], "appliesToKanji": ["*"]}]},
            {"id": "3", "kanji": [], "kana": [{"text": "ふり", "tags": [], "appliesToKanji": []}]},
            {"id": "4", "kanji": [{"text": "振り", "tags": []}],
             "kana": [{"text": "ふり", "tags": [], "appliesToKanji": ["*"]}]},
        ])
        self.assertEqual(lexicon.candidates(["男", 1]), ({"1", "2"}, "男", 1))
        self.assertEqual(lexicon.candidates(["男", "だん"]), ({"2"}, "男", None))
        # A reading alone means the word written in kana.
        self.assertEqual(lexicon.candidates(["ふり"]), ({"3"}, None, None))

    def test_a_sense_of_another_spelling_is_not_followed(self):
        words = [{"id": "10", "kanji": [{"text": "開ける", "tags": []},
                                       {"text": "明ける", "tags": []}],
                  "kana": [{"text": "あける", "tags": [], "appliesToKanji": ["*"]}],
                  "sense": [{"appliesToKanji": ["明ける"], "antonym": [["暮れる"]]}]},
                 {"id": "11", "kanji": [{"text": "暮れる", "tags": []}],
                  "kana": [{"text": "くれる", "tags": [], "appliesToKanji": ["*"]}]}]
        subjects = [word(1, "開ける", ["あける"]), word(2, "明ける", ["あける"]),
                    word(3, "暮れる", ["くれる"])]
        rows = [{"subject": 1, "reading": "あける", "method": "exact", "jmdict": ["10"]},
                {"subject": 2, "reading": "あける", "method": "exact", "jmdict": ["10"]},
                {"subject": 3, "reading": "くれる", "method": "exact", "jmdict": ["11"]}]
        found = wider.cross_references(rows, subjects, jmdict.Lexicon(words), rel.Notes())
        self.assertEqual(list(found["antonym"]), [(2, 3)])

    def test_part_of_speech_pairs_need_the_reading_too(self):
        pairs = wider.part_of_speech_pairs([
            word(1, "行", ["ぎょう"]), word(2, "行く", ["いく"], ["godan_verb"]),
            word(3, "急", ["きゅう"]), word(4, "急に", ["きゅうに"], ["adverb"]),
            word(5, "主", ["ぬし"]), word(6, "主に", ["おもに"], ["adverb"]),
            word(7, "罰", ["ばつ"]), word(8, "罰する", ["ばっする"], ["suru_verb"])])
        self.assertEqual([(r.a, r.b, r.evidence["ending"], r.evidence["changes"]) for r in pairs],
                         [(3, 4, "に", []), (7, 8, "する", ["sokuon"])])

    def test_ranks_count_from_one_and_ties_share_one(self):
        found, notes = wider.Found(), rel.Notes()
        lists = {"甲": [("乙", 0.8), ("丙", 0.6), ("丁", 0.6), ("戊", 0.5)]}
        ids = {"甲": 1, "乙": 2, "丙": 3, "丁": 4, "戊": 5}
        wider._measured(found, "m", lists, ids, "similarity", True, notes)
        self.assertEqual({b: found.by_pair[(1, b)]["m"]["a_ranks_b"] for b in (2, 3, 4, 5)},
                         {2: 1, 3: 2, 4: 2, 5: 4})
        self.assertEqual(found.by_pair[(1, 2)]["m"],
                         {"similarity": 0.8, "a_ranks_b": 1, "b_ranks_a": None})

    def test_a_card_listing_its_own_kanji_is_skipped(self):
        found, notes = wider.Found(), rel.Notes()
        wider._flashcards(found, kanji_sources.flashcards("250 試 試誠"), {"試": 1, "誠": 2},
                          notes)
        self.assertEqual(list(found.by_pair), [(1, 2)])
        self.assertEqual(notes.as_dict()["yencken_flashcards_lists_the_kanji_itself"]["count"], 1)


class Parsers(unittest.TestCase):
    def test_kanjium(self):
        self.assertEqual(kanji_sources.kanjium_groups("会\t今,令,会\n"), {"会": ("今", "令")})
        self.assertEqual(kanji_sources.kanjium_phonetic_of("清\t氵\t\t青\tx\n亜\t二\t\t\n"),
                         {"清": "青"})
        self.assertEqual(kanji_sources.kanjium_phonetics("青\tセイ、ショウ\t9\tMixed-reading phonetic"),
                         {"青": {"readings": ["せい", "しょう"], "kind": "mixed_reading"}})

    def test_yencken_and_kanjidist(self):
        self.assertEqual(kanji_sources.nearest("未 末 1 朱 0.833333"),
                         {"未": [("末", 1.0), ("朱", 0.833333)]})
        self.assertEqual(kanji_sources.flashcards("21 出 山\n22 分 合令"),
                         [(21, "出", ("山",)), (22, "分", ("合", "令"))])
        self.assertEqual(kanji_sources.kanjidist('{"nearest": {"人": {"今": 0.14, "入": 0.1}}}'),
                         {"人": [("入", 0.1), ("今", 0.14)]})

    def test_kanjidic2(self):
        self.assertEqual(kanji_sources.kanjidic2([{
            "literal": "派", "radicals": [{"type": "classical", "value": 85}],
            "misc": {"grade": 6, "strokeCounts": [9], "frequency": 164, "jlptLevel": 1},
            "readingMeaning": {"groups": [{"meanings": [
                {"lang": "en", "value": "faction"}, {"lang": "fr", "value": "faction"},
                {"lang": "en", "value": "group"}]}]}}]),
            {"派": {"grade": 6, "strokes": 9, "frequency": 164, "jlpt": 1, "radical": 85,
                   "meanings": ["faction", "group"]}})
        self.assertEqual(kanji_sources.kanjidic2([{"literal": "々"}])["々"]["meanings"], [])


if __name__ == "__main__":
    unittest.main()
