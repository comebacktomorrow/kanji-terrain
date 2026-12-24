"""T3a: the answer lists and parts of speech (terrain/answers.py), on the hand-built fixture."""

import unittest

from terrain import answers
from terrain.text import normalize_meaning
from terrain.wanikani import Meaning, Reading, Subject
from tests import fixture_subjects

KANJI_UE, AGERU, RADICAL_STROKE = 20440, 21750, 20010


class AnswerLists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.subjects = fixture_subjects.everything()
        readings, meanings, parts = answers.rows(cls.subjects)
        cls.readings, cls.meanings, cls.parts = readings, meanings, parts

    def of(self, rows, subject):
        return [r for r in rows if r["subject"] == subject]

    def test_a_kanji_reading_is_accepted_only_if_primary(self):
        ue = self.of(self.readings, KANJI_UE)
        self.assertEqual([(r["reading"], r["reading_type"], r["is_primary"], r["accepted"])
                          for r in ue][:3],
                         [("じょう", "onyomi", True, True), ("うえ", "kunyomi", False, False),
                          ("あ", "kunyomi", False, False)])
        self.assertEqual([r["position"] for r in ue], list(range(len(ue))))

    def test_every_reading_of_a_word_is_accepted(self):
        for s in self.subjects:
            if s.type == "vocabulary":
                self.assertTrue(all(r["accepted"] for r in self.of(self.readings, s.id)), s.id)

    def test_every_meaning_but_a_blacklisted_one_is_accepted(self):
        ageru = {m["meaning"]: m for m in self.of(self.meanings, AGERU)}
        self.assertEqual((ageru["To Raise"]["meaning_type"], ageru["To Raise"]["accepted"],
                          ageru["To Raise"]["normalized"]),
                         ("auxiliary_whitelist", True, "to raise"))
        self.assertEqual((ageru["To Lower Something"]["meaning_type"],
                          ageru["To Lower Something"]["accepted"]), ("blacklist", False))

    def test_meanings_are_normalized_by_the_files_own_rule(self):
        for m in self.meanings:
            self.assertEqual(m["normalized"], normalize_meaning(m["meaning"]))

    def test_every_reading_and_meaning_of_every_subject_is_listed(self):
        self.assertEqual(len(self.readings), sum(len(s.readings) for s in self.subjects))
        self.assertEqual(len(self.meanings), sum(len(s.meanings) for s in self.subjects))
        self.assertEqual(self.of(self.readings, RADICAL_STROKE), [])

    def test_parts_of_speech_in_wanikanis_order(self):
        self.assertEqual([p["part_of_speech"] for p in self.of(self.parts, AGERU)],
                         ["transitive_verb", "ichidan_verb"])
        self.assertEqual({p["subject"] for p in self.parts},
                         {s.id for s in self.subjects if s.parts_of_speech})

    def test_a_reading_listed_twice_is_kept_twice(self):
        # WaniKani lists し twice for 死, as on'yomi and as kun'yomi.
        shi = Subject(id=20680, type="kanji", level=10, characters="死",
                      readings=(Reading("し", True, "onyomi"), Reading("し", False, "kunyomi")),
                      meanings=(Meaning("Death", "primary"),))
        readings, _, _ = answers.rows([shi])
        self.assertEqual([(r["position"], r["reading_type"], r["accepted"]) for r in readings],
                         [(0, "onyomi", True), (1, "kunyomi", False)])


if __name__ == "__main__":
    unittest.main()
