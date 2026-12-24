"""T2: reading alignment, on the hand-built fixture (tests/fixture_subjects.py and the
JmdictFurigana and JMdict excerpts in tests/fixture_sources.py)."""

import unittest

from terrain import alignment as al
from terrain import relations as rel
from terrain.text import normalize_reading
from terrain.wanikani import Reading, Subject
from tests import fixture_sources, fixture_subjects

TEGAMI, GAKKOU, HAPPYOU, MITTSU, OTONA, HAYABAYA = 22060, 22050, 22460, 21730, 21810, 21910
NIN, HOUSOU_SURU, KAWAII, NIDAI, HAZURERU = 22690, 22140, 22350, 21840, 21880
HAZUSU, GAIJIN, GAIMU_DAIJIN = 22910, 21860, 22600
KANJI = {"手": 20500, "紙": 20800, "学": 20650, "早": 20600, "外": 20580, "大": 20460}


def kanji(characters, *readings):
    return Subject(id=1, type="kanji", level=1, characters=characters,
                   readings=tuple(Reading(text, primary, rtype)
                                  for text, primary, rtype in readings))


class Explain(unittest.TestCase):
    def test_a_plain_reading(self):
        self.assertEqual(al.explain("て", kanji("手", ("しゅ", True, "onyomi"),
                                                 ("て", False, "kunyomi"))),
                         ("て", "kunyomi", []))

    def test_rendaku_handakuten_and_sokuon(self):
        kami = kanji("紙", ("し", True, "onyomi"), ("かみ", False, "kunyomi"))
        self.assertEqual(al.explain("がみ", kami), ("かみ", "kunyomi", ["rendaku"]))
        hyou = kanji("表", ("ひょう", True, "onyomi"))
        self.assertEqual(al.explain("ぴょう", hyou), ("ひょう", "onyomi", ["handakuten"]))
        gaku = kanji("学", ("がく", True, "onyomi"))
        self.assertEqual(al.explain("がっ", gaku), ("がく", "onyomi", ["sokuon"]))

    def test_a_small_tsu_added_after_one_mora(self):
        mi = kanji("三", ("さん", True, "onyomi"), ("み", False, "kunyomi"))
        self.assertEqual(al.explain("みっ", mi), ("み", "kunyomi", ["sokuon"]))

    def test_rendaku_of_chi_as_it_is_written_now(self):
        # 世界中 せかいじゅう: the voiced ちゅう is written じゅう, not ぢゅう.
        naka = kanji("中", ("ちゅう", True, "onyomi"), ("なか", False, "kunyomi"))
        self.assertEqual(al.explain("じゅう", naka), ("ちゅう", "onyomi", ["rendaku"]))

    def test_a_listed_reading_beats_a_sound_change(self):
        # 大 has both たい and だい: だい is a reading, not たい voiced.
        dai = kanji("大", ("たい", True, "onyomi"), ("だい", False, "onyomi"))
        self.assertEqual(al.explain("だい", dai), ("だい", "onyomi", []))

    def test_no_reading_explains_it(self):
        self.assertIsNone(al.explain("きょう", kanji("今", ("こん", True, "onyomi"))))


class AlignFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = rel.Notes()
        cls.words, cls.segments = al.align(
            fixture_subjects.everything(), al.furigana_index(fixture_sources.FURIGANA),
            al.jmdict_tag_index(fixture_sources.JMDICT_WORDS), cls.notes)
        cls.by_word = {(w["subject"], w["reading"]): w for w in cls.words}

    def word(self, subject, reading):
        return self.by_word[(subject, reading)]

    def segs(self, subject, reading):
        return [(s["characters"], s["kana"], s["kind"], s["kanji"], s["base_reading"],
                 s["reading_type"], s["changes"])
                for s in self.segments if (s["subject"], s["reading"]) == (subject, reading)]

    def test_okurigana_is_its_own_segment(self):
        self.assertEqual(self.segs(HAZURERU, "はずれる"), [
            ("外", "はず", "kanji", KANJI["外"], "はず", "kunyomi", []),
            ("れる", "れる", "kana", None, None, None, None)])

    def test_rendaku(self):
        self.assertEqual(self.segs(TEGAMI, "てがみ"), [
            ("手", "て", "kanji", KANJI["手"], "て", "kunyomi", []),
            ("紙", "がみ", "kanji", KANJI["紙"], "かみ", "kunyomi", ["rendaku"])])

    def test_sokuon_and_handakuten(self):
        self.assertEqual(self.segs(GAKKOU, "がっこう")[0][4:], ("がく", "onyomi", ["sokuon"]))
        self.assertEqual([s[6] for s in self.segs(HAPPYOU, "はっぴょう")],
                         [["sokuon"], ["handakuten"]])

    def test_a_small_tsu_added(self):
        self.assertEqual(self.segs(MITTSU, "みっつ")[0][4:], ("み", "kunyomi", ["sokuon"]))

    def test_the_iteration_mark_is_the_kanji_it_repeats(self):
        segs = self.segs(HAYABAYA, "はやばや")
        self.assertEqual([s[3] for s in segs], [KANJI["早"], KANJI["早"]])
        self.assertEqual(segs[1][1:], ("ばや", "kanji", KANJI["早"], "はや", "kunyomi",
                                       ["rendaku"]))

    def test_jukujikun(self):
        self.assertEqual(self.segs(OTONA, "おとな"),
                         [("大人", "おとな", "kanji_group", None, None, None, None)])
        self.assertEqual(self.word(OTONA, "おとな")["irregular"], ["jukujikun", "kanji_group"])

    def test_an_affix_marker_is_not_read(self):
        w = self.word(NIN, "にん")
        self.assertEqual(w["method"], "without_affix_marker")
        self.assertEqual([s[:2] for s in self.segs(NIN, "にん")], [("人", "にん")])

    def test_kana_outside_the_kanji(self):
        self.assertEqual(self.word(HOUSOU_SURU, "ほうそうする")["method"], "outer_kana_apart")
        self.assertEqual([s[:3] for s in self.segs(HOUSOU_SURU, "ほうそうする")],
                         [("放", "ほう", "kanji"), ("送", "そう", "kanji"),
                          ("する", "する", "kana")])

    def test_what_cannot_be_aligned_is_reported_not_guessed(self):
        kawaii = self.word(KAWAII, "かわいい")
        self.assertFalse(kawaii["aligned"])
        self.assertEqual(self.segs(KAWAII, "かわいい"), [])
        # JMdict still knows the word, and that its reading is ateji.
        self.assertEqual((kawaii["irregular"], kawaii["jmdict"], kawaii["sources"]),
                         (["ateji"], ["1577200"], ["jmdict", "wanikani"]))
        nidai = self.word(NIDAI, "にだい")
        self.assertEqual((nidai["aligned"], nidai["jmdict"], nidai["sources"]),
                         (False, [], ["wanikani"]))
        reported = self.notes.as_dict()["reading_not_aligned"]["examples"]
        self.assertIn([KAWAII, "可愛い", "かわいい"], reported)
        self.assertIn([NIDAI, "二台", "にだい"], reported)

    def test_every_alignment_adds_up_to_its_word(self):
        subjects = {s.id: s for s in fixture_subjects.everything()}
        for w in self.words:
            if not w["aligned"]:
                continue
            segs = [s for s in self.segments if (s["subject"], s["reading"]) ==
                    (w["subject"], w["reading"])]
            self.assertEqual("".join(s["characters"] for s in segs),
                             subjects[w["subject"]].characters.strip("〜"))
            self.assertEqual("".join(s["kana"] for s in segs), normalize_reading(w["reading"]))
            self.assertEqual([s["position"] for s in segs], list(range(len(segs))))

    def test_every_word_reading_is_accounted_for(self):
        expected = {(s.id, r.text) for s in fixture_subjects.everything()
                    if s.type == "vocabulary" for r in s.readings}
        self.assertEqual(set(self.by_word), expected)

    def test_a_katakana_spelling_does_not_hide_the_hiragana_one(self):
        # JMdict lists 上がる as あがる and as アガる; the hiragana entry is the one kept.
        index = al.furigana_index([
            {"text": "上がる", "reading": "アガる", "furigana": [{"ruby": "上", "rt": "ア"},
                                                              {"ruby": "がる"}]},
            {"text": "上がる", "reading": "あがる", "furigana": [{"ruby": "上", "rt": "あ"},
                                                              {"ruby": "がる"}]}])
        self.assertEqual(index["folded"][("上がる", "あがる")]["reading"], "あがる")


class ReadingAgreement(unittest.TestCase):
    """T3a: how two words that share a kanji read it, by the alignment."""

    @classmethod
    def setUpClass(cls):
        subjects = fixture_subjects.everything()
        _, segments = al.align(subjects, al.furigana_index(fixture_sources.FURIGANA),
                               al.jmdict_tag_index(fixture_sources.JMDICT_WORDS), rel.Notes())
        cls.plain, _ = rel.derive(subjects)
        cls.relations = al.reading_agreement(cls.plain, segments)
        cls.index = {r.key: r for r in cls.relations}

    def via(self, x, y, kanji):
        r = self.index[("shared_kanji", min(x, y), max(x, y))]
        return next(v for v in r.evidence["via"] if v["subject"] == kanji)

    def test_the_same_reading(self):
        self.assertEqual(self.via(HAZURERU, HAZUSU, KANJI["外"])["reading_agreement"], "same")

    def test_another_reading_and_which(self):
        v = self.via(GAIJIN, HAZURERU, KANJI["外"])
        self.assertEqual((v["reading_agreement"], v["a_readings"], v["b_readings"]),
                         ("other", ["がい"], ["はず"]))

    def test_unknown_when_a_word_is_read_as_a_whole(self):
        # 大人 is jukujikun: no reading of 大 is its own, so the agreement is unknown.
        v = self.via(OTONA, GAIMU_DAIJIN, KANJI["大"])
        self.assertEqual((v["reading_agreement"], v["a_readings"], v["b_readings"]),
                         ("unknown", [], ["だい"]))

    def test_other_relations_pass_through_unchanged(self):
        self.assertEqual([r for r in self.relations if r.type != "shared_kanji"],
                         [r for r in self.plain if r.type != "shared_kanji"])
        for r in self.relations:
            if r.type == "shared_kanji":
                for v in r.evidence["via"]:
                    self.assertIn(v["reading_agreement"], ("same", "other", "unknown"))


if __name__ == "__main__":
    unittest.main()
