"""T7: the atlas as the build uses it (terrain/atlas.py): the cut's positions kept, new subjects
placed, hidden ones left out.

Hand-written vectors on a made-up atlas of a dozen subjects, where each placement can be worked
out by hand: the cut's positions and regions are below, the "model's" cosines are the neighbour
lists in EMB, and the relations are a few has_component links.
"""

import math
import tempfile
import unittest
from pathlib import Path

from terrain import atlas
from terrain import relations as rel
from terrain.embeddings import Embeddings
from terrain.wanikani import Meaning, Subject

GAP = 0.02
A, B, C, D, E, K1, K2, U, X = 1, 2, 3, 4, 5, 6, 7, 21, 99  # X: placed by the cut, since hidden
F, H, Q, G, N = 10, 11, 12, 20, 30  # new since the cut

SUBJECTS = {A: ("kanji", "Dog"), B: ("kanji", "Cat"), C: ("kanji", "Cow"),
            D: ("kanji", "Theory"), E: ("kanji", "Idea"), K1: ("kanji", "Wolf"),
            K2: ("kanji", "Fox"), U: ("kana_vocabulary", "Hello"),
            F: ("vocabulary", "Puppy"), H: ("vocabulary", "Dog"), Q: ("vocabulary", "Whelp"),
            G: ("kana_vocabulary", "Yes"), N: ("vocabulary", "Zzz")}
POSITIONS = {A: (0.0, 0.0), B: (0.1, 0.0), C: (0.2, 0.0), D: (1.0, 1.0), E: (1.1, 1.0),
             K1: (0.4, 0.4), K2: (0.6, 0.6), X: (0.5, 0.5), U: (-1.0, -1.0)}
# The model's nearest meanings (nearest first). "zzz" has none: no vector yet.
EMB = Embeddings("test", {}, {}, {}, {
    "puppy": [("dog", 0.9), ("cat", 0.8), ("cow", 0.7), ("theory", 0.1), ("idea", 0.05)],
    "dog": [("puppy", 0.9), ("cat", 0.85), ("wolf", 0.8), ("cow", 0.6)],
    "cat": [("dog", 0.85), ("puppy", 0.8), ("cow", 0.7)],
    "whelp": [("wolf", 0.8), ("fox", 0.8)],
    "yes": [("idea", 0.3)],
})
RELATIONS = [rel.Relation(F, A, "has_component", {}), rel.Relation(H, A, "has_component", {}),
             rel.Relation(Q, K1, "has_component", {}), rel.Relation(Q, K2, "has_component", {}),
             rel.Relation(N, D, "has_component", {}), rel.Relation(A, B, "shared_component", {})]


def subject(sid):
    kind, meaning = SUBJECTS[sid]
    return Subject(id=sid, type=kind, level=1, characters=str(sid),
                   meanings=(Meaning(meaning, "primary"),))


def region(level, parent, name, members, linked=True):
    return {"level": level, "parent": parent, "name": name, "linked": linked, "x": 0.0,
            "y": 0.0, "radius": 0.1, "members": members}


def cut_of(name, space, regions, members, levels):
    recipe = {"map": name, "source_space": space, "layout": {"separation": {"gap": GAP}}}
    return atlas.MapCut(name, recipe, levels, regions, dict(POSITIONS), members)


def make_atlas():
    meaning = cut_of(
        "meaning", {"kind": "meaning_vectors"},
        {1: region(1, None, "animals", 6), 2: region(1, None, "thought", 2),
         3: region(1, None, "greetings", 1), 4: region(3, 1, "dogs, cats", 2),
         5: region(3, 1, "cows", 1), 6: region(3, 1, "wild", 3), 7: region(3, 2, "thought", 2),
         8: region(3, 3, "greetings", 1)},
        {A: 4, B: 4, C: 5, K1: 6, K2: 6, X: 6, D: 7, E: 7, U: 8},
        [{"level": 1, "name": "broad", "regions": 3, "description": ""},
         {"level": 3, "name": "fine", "regions": 5, "description": ""}])
    unlinked = region(3, 3, "no relation of this map's types", 1, linked=False)
    unlinked.update(x=-1.0, y=-1.0)
    shape = cut_of(
        "shape", {"kind": "relations", "types": ["has_component", "shared_component"]},
        {1: region(2, None, "animals", 6), 2: region(2, None, "thought", 2),
         3: region(2, None, "no relation of this map's types", 1, linked=False),
         4: region(3, 1, "dogs", 2), 5: region(3, 1, "the rest", 4), 6: region(3, 2, "thought", 2),
         7: unlinked},
        {A: 4, B: 4, C: 5, K1: 5, K2: 5, X: 5, D: 6, E: 6, U: 7},
        [{"level": 2, "name": "middle", "regions": 2, "description": ""},
         {"level": 3, "name": "fine", "regions": 3, "description": ""}])
    return atlas.Atlas("atlas-test", {"version": "atlas-test"}, {"meaning": meaning, "shape": shape})


IN_BUILD = [A, B, C, D, E, K1, K2, U, F, H, Q, G, N]  # X is not


def place(ids=IN_BUILD, notes=None):
    notes = notes or rel.Notes()
    placed = atlas.place(make_atlas(), [subject(s) for s in ids], RELATIONS, EMB, notes)
    positions = {(p["map"], p["subject"]): ((p["x"], p["y"]), p["placed"])
                 for p in placed.positions}
    members = {(m["map"], m["subject"]): m["region"] for m in placed.members}
    return placed, positions, members


class Placing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = rel.Notes()
        cls.placed, cls.positions, cls.members = place(notes=cls.notes)

    def point(self, name, sid):
        return self.positions[(name, sid)][0]

    def assert_spread(self, name, sid):
        """No other subject, and no point the cut made, within a gap of it."""
        p = self.point(name, sid)
        others = [q for (m, s), (q, _) in self.positions.items() if m == name and s != sid]
        for q in others + list(POSITIONS.values()):
            self.assertGreaterEqual(math.dist(p, q), GAP - 1e-12, (name, sid, q))

    def test_the_cut_subjects_keep_their_positions_and_regions(self):
        for name in ("meaning", "shape"):
            for sid in (A, B, C, D, E, K1, K2, U):
                self.assertEqual(self.positions[(name, sid)], (POSITIONS[sid], 0))
        self.assertEqual(self.members[("meaning", C)], 5)

    def test_a_hidden_subject_is_left_out(self):
        self.assertNotIn(("meaning", X), self.positions)
        self.assertEqual(self.placed.counts["meaning"]["left_out"], 1)

    def test_a_new_word_goes_where_its_nearest_meanings_weigh_most(self):
        # Puppy: dog 0.9 and cat 0.8 (region 4, 1.7) outweigh cow 0.7 (region 5) and theory and
        # idea (region 7, 0.15); it lands at dog and cat's weighted mean, which is free.
        self.assertEqual(self.members[("meaning", F)], 4)
        (x, y), placed = self.positions[("meaning", F)]
        self.assertEqual(placed, 1)
        self.assertAlmostEqual(x, 0.08 / 1.7, places=12)
        self.assertEqual(y, 0.0)

    def test_the_same_primary_meaning_is_nearest_of_all(self):
        # The word 犬 ("Dog") beside the kanji: dog 1.0, cat 0.85 -> region 4; its target
        # (0.046, 0) is within a gap of Puppy, placed first, so it moves to the nearest free point.
        self.assertEqual(self.members[("meaning", H)], 4)
        target = (0.85 * 0.1 / 1.85, 0.0)
        self.assertNotEqual(self.point("meaning", H), target)
        self.assertLess(math.dist(self.point("meaning", H), target), 3 * GAP)
        self.assert_spread("meaning", H)

    def test_a_hidden_subjects_point_stays_taken(self):
        # Whelp's neighbours are wolf and fox, whose mean is exactly where the hidden X was.
        self.assertEqual(self.members[("meaning", Q)], 6)
        self.assertNotEqual(self.point("meaning", Q), POSITIONS[X])
        self.assert_spread("meaning", Q)

    def test_on_a_relation_map_a_subject_with_no_link_joins_the_unlinked_region(self):
        self.assertEqual(self.members[("shape", G)], 7)
        self.assertLess(math.dist(self.point("shape", G), POSITIONS[U]), 3 * GAP)
        self.assert_spread("shape", G)
        self.assertEqual(self.placed.counts["shape"]["placed_in_the_unlinked_region"], 1)

    def test_on_a_relation_map_a_word_goes_to_its_kanji(self):
        self.assertEqual(self.members[("shape", F)], 4)
        self.assertEqual(self.members[("shape", Q)], 5)
        self.assert_spread("shape", F)

    def test_a_subject_without_a_vector_is_placed_by_its_relations_and_noted(self):
        self.assertEqual(self.members[("meaning", N)], 7)
        self.assert_spread("meaning", N)
        self.assertEqual(self.notes.as_dict()["atlas_placed_by_the_other_space"]["examples"],
                         [["meaning", N]])

    def test_every_subject_has_a_position_and_a_region_on_every_map(self):
        for name in ("meaning", "shape"):
            self.assertEqual({s for (m, s) in self.positions if m == name}, set(IN_BUILD))
            self.assertEqual({s for (m, s) in self.members if m == name}, set(IN_BUILD))

    def test_members_are_counted_up_the_levels(self):
        count = {(r["map"], r["region"]): r["members"] for r in self.placed.regions}
        # Region 4 (dogs, cats): A, B, Puppy, Dog. Animals: those, C, K1, K2, Whelp (X is gone).
        self.assertEqual(count[("meaning", 4)], 4)
        self.assertEqual(count[("meaning", 1)], 8)
        self.assertEqual(sum(count[("meaning", r)] for r in (1, 2, 3)), len(IN_BUILD))

    def test_adding_a_subject_moves_no_other(self):
        # WaniKani numbers new subjects upwards: the newest has the highest id.
        _, without, _ = place([s for s in IN_BUILD if s != N])
        _, with_it, _ = place()
        for key, value in without.items():
            self.assertEqual(with_it[key], value, key)

    def test_removing_a_subject_moves_no_other(self):
        _, fewer, _ = place([s for s in IN_BUILD if s != E])
        for key, value in fewer.items():
            self.assertEqual(self.positions[key], value, key)

    def test_the_same_inputs_give_the_same_places(self):
        self.assertEqual(place()[1], self.positions)

    def test_leaving_one_out_puts_a_cut_subject_back_in_its_region(self):
        found = atlas.leave_one_out(make_atlas(), "meaning", [subject(s) for s in IN_BUILD],
                                    RELATIONS, EMB, [B])
        region, (x, y), how = found[B]
        # Cat: dog 0.85 (region 4) against cow 0.7 (region 5): back in region 4, at the dog.
        self.assertEqual((region, (x, y), how), (4, (0.0, 0.0), "neighbours"))


class Stale(unittest.TestCase):
    """T7.2: a cut subject whose source has changed is stale; its position does not move."""

    def build(self, subjects):
        cut = make_atlas()
        meaning, shape = cut.maps["meaning"], cut.maps["shape"]
        digest = atlas.source_digest
        meaning.sources.update({A: (digest(meaning.recipe["source_space"], "dog", ()), [B, C]),
                                B: (digest(meaning.recipe["source_space"], "cat", ()), [A])})
        shape.sources.update({A: (digest(shape.recipe["source_space"], None, [B]), [B]),
                              B: (digest(shape.recipe["source_space"], None, [A]), [A])})
        placed = atlas.place(cut, subjects, RELATIONS, EMB, rel.Notes())
        return {(p["map"], p["subject"]): p for p in placed.positions}, placed.counts

    def test_a_changed_meaning_is_stale_and_keeps_its_place(self):
        hound = Subject(id=A, type="kanji", level=1, characters=str(A),
                        meanings=(Meaning("Hound", "primary"),))
        # B: the same primary meaning, with an alternative added: what placed it has not changed.
        kitty = Subject(id=B, type="kanji", level=1, characters=str(B),
                        meanings=(Meaning("Cat", "primary"), Meaning("Kitty", "alternative")))
        rows, counts = self.build([hound, kitty] + [subject(s) for s in IN_BUILD if s not in (A, B)])
        a = rows[("meaning", A)]
        self.assertEqual((a["stale"], (a["x"], a["y"]), a["placed"]), (1, POSITIONS[A], 0))
        # "hound" has no neighbours in the vectors: neither of its nearest at the cut remains.
        self.assertEqual(a["source_shift"], 1.0)
        self.assertEqual((rows[("meaning", B)]["stale"], rows[("meaning", B)]["source_shift"]), (0, None))
        self.assertEqual(counts["meaning"]["stale"], 1)

    def test_on_a_relation_map_new_links_make_it_stale(self):
        rows, _ = self.build([subject(s) for s in IN_BUILD])
        # A gained Puppy and Dog (has_component); B's one link (A) is as it was.
        self.assertEqual(rows[("shape", A)]["stale"], 1)
        self.assertEqual(rows[("shape", B)]["stale"], 0)
        self.assertEqual(rows[("shape", A)]["source_shift"], 0.0)  # B is still its nearest
        # A subject the cut kept no source for (an atlas from before T7.2) is never stale.
        self.assertEqual(rows[("shape", C)]["stale"], 0)


# T7.2's placement on a map whose regions touch: two clusters, L around (0, 0) and R around (1, 0).
L1, L2, L3, L4, R1, R2, R3, P1, P2 = 101, 102, 103, 104, 201, 202, 203, 300, 301
TOUCH_POSITIONS = {L1: (0.0, 0.0), L2: (0.02, 0.0), L3: (0.0, 0.02), L4: (0.02, 0.02),
                   R1: (1.0, 0.0), R2: (1.02, 0.0), R3: (1.0, 0.02)}
TOUCH_MEANINGS = {L1: "l one", L2: "l two", L3: "l three", L4: "l four", R1: "r one",
                  R2: "r two", R3: "r three", P1: "probe", P2: "steady"}
TOUCH_EMB = Embeddings("test", {}, {}, {}, {
    # Scattered: R weighs 1.8 against L's 1.5, but L's three sit together and R's two do too.
    "probe": [("r one", 0.9), ("r two", 0.9), ("l one", 0.5), ("l two", 0.5), ("l three", 0.5)],
    # Together: all four in L.
    "steady": [("l one", 0.8), ("l two", 0.8), ("l three", 0.7), ("l four", 0.7)],
})


def touching_atlas():
    regions = {1: region(1, None, "left", 4), 2: region(1, None, "right", 3)}
    members = {s: (1 if s < 200 else 2) for s in TOUCH_POSITIONS}
    recipe = {"map": "meaning", "source_space": {"kind": "meaning_vectors"},
              "layout": {"separation": {"gap": 0.005}}, "regions": {"touching": True}}
    cut = atlas.MapCut("meaning", recipe, [{"level": 1, "name": "broad", "regions": 2,
                                            "description": ""}], regions, dict(TOUCH_POSITIONS),
                       members, borders=[(1, 1, 2, 3)])
    return atlas.Atlas("atlas-touch", {"version": "atlas-touch"}, {"meaning": cut})


class TouchingPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subjects = [Subject(id=s, type="vocabulary", level=1, characters=str(s),
                            meanings=(Meaning(t, "primary"),)) for s, t in TOUCH_MEANINGS.items()]
        placed = atlas.place(touching_atlas(), subjects, [], TOUCH_EMB, rel.Notes())
        cls.rows = {p["subject"]: p for p in placed.positions}
        cls.members = {m["subject"]: m["region"] for m in placed.members}
        cls.counts = placed.counts["meaning"]
        cls.borders = placed.borders

    def test_scattered_neighbours_are_not_averaged_and_a_disagreement_is_flagged(self):
        # Not the weighted mean of all five (half way across the map): the larger group, L.
        p = self.rows[P1]
        self.assertLess(math.dist((p["x"], p["y"]), (0.01, 0.0067)), 0.02)
        # It lands among L, so its region is L's; its source neighbours chose R: flagged.
        self.assertEqual((self.members[P1], p["flagged"], p["placed"]), (1, 1, 1))

    def test_neighbours_that_sit_together_are_averaged(self):
        p = self.rows[P2]
        self.assertLess(math.dist((p["x"], p["y"]), (0.0087, 0.0087)), 0.02)
        self.assertEqual((self.members[P2], p["flagged"]), (1, 0))
        self.assertEqual(self.counts["flagged"], 1)

    def test_the_borders_are_carried(self):
        self.assertEqual(self.borders, [{"map": "meaning", "level": 1, "a": 1, "b": 2, "touching": 3}])


class File(unittest.TestCase):
    def test_what_is_written_is_what_is_read(self):
        cut = make_atlas()
        with tempfile.TemporaryDirectory() as tmp:
            path = atlas.write(Path(tmp) / "a.sqlite", cut)
            again = atlas.load(path)
            second = atlas.write(Path(tmp) / "b.sqlite", again)
            self.assertEqual(path.read_bytes(), second.read_bytes())
        self.assertEqual(again.version, cut.version)
        for name in cut.maps:
            for what in ("recipe", "levels", "regions", "positions", "members", "borders",
                         "sources"):
                self.assertEqual(getattr(again.maps[name], what), getattr(cut.maps[name], what))

    def test_t72s_parts_survive_the_file(self):
        cut = touching_atlas()
        m = cut.maps["meaning"]
        m.regions[1]["pieces"] = 1
        m.sources.update({L1: ("0123456789abcdef", [L2, L3])})
        with tempfile.TemporaryDirectory() as tmp:
            again = atlas.load(atlas.write(Path(tmp) / "t.sqlite", cut)).maps["meaning"]
        self.assertEqual((again.regions[1]["pieces"], "pieces" in again.regions[2]), (1, False))
        self.assertEqual(again.borders, [(1, 1, 2, 3)])
        self.assertEqual(again.sources, {L1: ("0123456789abcdef", [L2, L3])})

    def test_no_atlas_leaves_the_tables_empty(self):
        placed = atlas.place(None, [subject(A)], [], EMB, rel.Notes())
        self.assertEqual((placed.maps, placed.positions, placed.counts), ([], [], {}))


if __name__ == "__main__":
    unittest.main()
