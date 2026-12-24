"""T4a's meaning vectors and `close_meaning` (terrain/embeddings.py)."""

import tempfile
import unittest
from pathlib import Path

from terrain import embeddings
from terrain import relations as rel
from terrain.embeddings import Embeddings
from terrain.wanikani import Meaning, Subject
from tests import fixture_embeddings, fixture_subjects


def subject(id, *meanings, blacklisted=()):
    return Subject(id=id, type="kanji", level=1, characters=str(id),
                   meanings=tuple(Meaning(m, "primary" if i == 0 else "secondary")
                                  for i, m in enumerate(meanings))
                   + tuple(Meaning(m, "blacklist") for m in blacklisted))


def listed(pairs):
    """Symmetric neighbour lists from {(x, y): cosine}, nearest first, ties by text."""
    out = {}
    for (x, y), c in pairs.items():
        out.setdefault(x, []).append((y, c))
        out.setdefault(y, []).append((x, c))
    return {t: sorted(n, key=lambda p: (-p[1], p[0])) for t, n in out.items()}


COSINES = {("region", "territory"): 0.8, ("territory", "zone"): 0.7, ("area", "territory"): 0.6,
           ("area", "region"): 0.75, ("region", "zone"): 0.72, ("area", "zone"): 0.7,
           ("apple", "territory"): 0.1, ("apple", "region"): 0.1, ("apple", "area"): 0.1,
           ("apple", "zone"): 0.1}
# 1 Territory, 2 Region/Area, 3 Area (shares "area" with 2), 4 Zone, 5 Apple
SUBJECTS = [subject(1, "Territory", blacklisted=("Apple",)), subject(2, "Region", "Area"),
            subject(3, "Area"), subject(4, "Zone"), subject(5, "Apple")]


def emb(cosines=COSINES):
    texts = {t for pair in cosines for t in pair}
    return Embeddings("test", {"model": "test"}, {}, {t: b"" for t in texts}, listed(cosines))


class CloseMeaning(unittest.TestCase):
    def relations(self, k=embeddings.K, e=None):
        notes = rel.Notes()
        found = embeddings.close_meanings(SUBJECTS, e or emb(), notes, k=k)
        return {(r.a, r.b): r.evidence for r in found}, notes

    def test_the_closest_pair_of_meanings_and_each_sides_rank(self):
        found, _ = self.relations()
        self.assertEqual(found[(1, 2)], {"a_meaning": "territory", "b_meaning": "region",
                                         "cosine": 0.8, "a_ranks_b": 1, "b_ranks_a": 1,
                                         "a_accepts_b_meaning": False,
                                         "b_accepts_a_meaning": False})

    def test_subjects_that_share_a_meaning_are_shared_meanings_not_close_ones(self):
        found, _ = self.relations()
        self.assertNotIn((2, 3), found)

    def test_equal_cosines_share_a_rank(self):
        found, _ = self.relations()
        # Zone's nearest: Region 0.72, then Territory and Area at 0.7, both second.
        self.assertEqual(found[(1, 4)]["b_ranks_a"], 2)
        self.assertEqual(found[(3, 4)]["b_ranks_a"], 2)
        self.assertEqual(found[(2, 4)]["b_ranks_a"], 1)

    def test_a_pair_is_kept_when_either_side_ranks_the_other_within_k(self):
        found, _ = self.relations(k=1)
        # Apple (5) ranks everything equal first; nobody ranks Apple first but Apple itself.
        self.assertEqual(found[(1, 5)]["a_ranks_b"], 4)
        self.assertEqual(found[(1, 5)]["b_ranks_a"], 1)
        self.assertNotIn((1, 4), found)  # Territory ranks Zone 2nd, Zone ranks it 2nd

    def test_a_blacklisted_meaning_is_not_a_subjects_english(self):
        found, _ = self.relations()
        self.assertEqual(found[(1, 5)]["a_meaning"], "territory")
        self.assertNotEqual(found[(1, 5)]["cosine"], 1.0)

    def test_a_pair_listed_both_ways_takes_the_first_meanings_list(self):
        lists = listed(COSINES)
        lists["territory"] = [(o, 0.9 if o == "region" else c) for o, c in lists["territory"]]
        e = Embeddings("test", {}, {}, {}, lists)
        found, _ = self.relations(e=e)
        self.assertEqual(found[(1, 2)]["cosine"], 0.8)  # "region" < "territory"

    def test_a_subject_with_nothing_near_is_noted(self):
        _, notes = self.relations(e=emb({("region", "territory"): 0.8}))
        self.assertIn(3, notes.as_dict()["close_meaning_nothing_near"]["examples"])


class CloseMeaningAcceptance(unittest.TestCase):
    """T4a.1: whether each side would mark the other's closest meaning right, by the device."""

    def test_each_side_by_its_own_tolerance_and_blacklist(self):
        subjects = [subject(1, "Cats"), subject(2, "Cat"), subject(3, "Kitten", blacklisted=("Cat",))]
        e = Embeddings("test", {}, {}, {}, listed({("cat", "cats"): 0.9, ("cat", "kitten"): 0.8,
                                                   ("cats", "kitten"): 0.7}))
        found = {(r.a, r.b): r.evidence
                 for r in embeddings.close_meanings(subjects, e, rel.Notes())}
        # "cats" takes "cat" as a near miss; "cat", three letters, takes no edit.
        self.assertEqual((found[(1, 2)]["a_accepts_b_meaning"],
                          found[(1, 2)]["b_accepts_a_meaning"]), (True, False))
        # Kitten blacklists "cat".
        self.assertEqual((found[(2, 3)]["a_accepts_b_meaning"],
                          found[(2, 3)]["b_accepts_a_meaning"]), (False, False))


class VectorsFile(unittest.TestCase):
    def test_what_the_file_holds_comes_back(self):
        e = fixture_embeddings.embeddings([], texts=["raise", "to raise", "outside"])
        with tempfile.TemporaryDirectory() as tmp:
            path = fixture_embeddings.write(Path(tmp) / "vectors.sqlite", e)
            loaded = embeddings.load(path)
        self.assertEqual((loaded.key, loaded.recipe, loaded.calibration),
                         (e.key, e.recipe, e.calibration))
        self.assertEqual(loaded.vectors, e.vectors)
        self.assertEqual(loaded.neighbours, e.neighbours)
        self.assertEqual(loaded.neighbours["raise"][0][0], "to raise")

    def test_vectors_of_another_meaning_rule_are_refused(self):
        e = fixture_embeddings.embeddings([], texts=["raise"])
        with tempfile.TemporaryDirectory() as tmp:
            path = fixture_embeddings.write(Path(tmp) / "vectors.sqlite", e)
            import sqlite3
            db = sqlite3.connect(path)
            with db:
                db.execute("UPDATE meta SET value = '{\"meaning_rule\": \"other\"}' "
                           "WHERE key = 'input'")
            db.close()
            with self.assertRaises(ValueError):
                embeddings.load(path)

    def test_every_meaning_in_the_answer_lists_gets_its_vector_or_a_note(self):
        e = fixture_embeddings.embeddings([], texts=["raise", "outside"])
        notes = rel.Notes()
        rows = embeddings.vector_rows([{"normalized": "raise"}, {"normalized": "raise"},
                                       {"normalized": "above"}], e, notes)
        self.assertEqual([(r["model"], r["text"]) for r in rows],
                         [("fixture-trigrams", "raise")])
        self.assertEqual(notes.as_dict()["meaning_without_a_vector"]["examples"], ["above"])

    def test_the_stand_in_puts_shared_letters_near(self):
        e = fixture_embeddings.embeddings(fixture_subjects.core())
        self.assertEqual(e.neighbours["to raise"][0][0], "raise")


if __name__ == "__main__":
    unittest.main()
