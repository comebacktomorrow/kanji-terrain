"""T6: where the parts sit (terrain/layout.py), on BRIEF.md T6's own cases.

Hand-written vectors: each pair of the brief's table, present or absent, with the element and the
slot, and the cases made to fail. KanjiVG's trees come from tests/fixture_kanjivg.py (an
excerpt, cut to structure); the subjects are made here, one kanji each, with made-up ids.
"""

import unittest

from terrain import layout
from terrain import relations as rel
from terrain.wanikani import Meaning, Subject
from tests import fixture_kanjivg

KANJI = "域地両敵枚領頭感味古吟冷今令貝頁減惑折析"
IDS = {ch: 100 + i for i, ch in enumerate(KANJI)}


def kanji(ch):
    return Subject(id=IDS[ch], type="kanji", level=1, characters=ch,
                   meanings=(Meaning(ch, "primary"),))


LISTED = [
    {"parts": ["或", "咸"], "example": ["域", "減"], "note": "the brief's pair"},
    {"parts": ["扌", "木"], "example": ["折", "析"], "note": "on the left"},
    {"parts": ["或", "咸"], "example": ["域", "感"], "note": "an example in two slots"},
    {"parts": ["礻", "衤"], "example": ["福", "複"], "note": "parts no kanji here has"},
]


def look_alike():
    """The whole-character relations the build would already have for these kanji."""
    def pair(x, y, rtype, evidence, sources):
        a, b = sorted((IDS[x], IDS[y]))
        return rel.Relation(a, b, rtype, evidence, sources)
    return [pair("貝", "頁", "visually_similar", {"listed_by": [{"subject": IDS["頁"],
                                                                 "position": 1}]},
                 ("wanikani",)),
            pair("今", "令", "shape_neighbour", {"found_by": ["kanjium_lookalikes"],
                                                "kanjium_lookalikes": {"listed_by": []}},
                 ("kanjium_lookalikes", "wanikani"))]


class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kanjivg = layout.parse(fixture_kanjivg.XML.encode("utf-8"))
        cls.notes = rel.Notes()
        cls.subjects = [kanji(ch) for ch in KANJI] + [
            Subject(id=999, type="kanji", level=1, characters="𪚥",
                    meanings=(Meaning("Nowhere", "primary"),))]
        cls.result = layout.derive(cls.subjects, cls.kanjivg, look_alike(), cls.notes, LISTED)
        cls.relations = {(r.type, r.a, r.b): r for r in cls.result.relations}

    def between(self, rtype, x, y):
        a, b = sorted((IDS[x], IDS[y]))
        found = self.relations.get((rtype, a, b))
        return found and found.evidence["via"]

    def slots(self, x, y):
        via = self.between("same_slot_part", x, y)
        return via and [(v["element"], v["path"], v["depth"]) for v in via]

    # The brief's table, present.
    def test_iki_and_chi_share_earth_on_the_left(self):
        self.assertEqual(self.slots("域", "地"), [("土", "left", 1)])

    def test_teki_and_mai_share_the_striking_hand_on_the_right_and_only_it(self):
        # 攵's own parts (𠂉 at right/top, 乂 at right/bottom) are inside it in both: not repeated.
        self.assertEqual(self.slots("敵", "枚"), [("攵", "right", 1)])

    def test_ryou_and_atama_share_the_head_on_the_right(self):
        self.assertEqual(self.slots("領", "頭"), [("頁", "right", 1)])

    # Made to fail.
    def test_iki_and_ryou_share_one_only_where_it_has_no_place(self):
        # 一 is in both, but 両's parts carry no position, and 域's 一 sits in the unplaced
        # middle of 或.
        self.assertIsNone(self.slots("域", "両"))

    def test_the_same_element_in_different_slots_is_not_a_shared_slot(self):
        # 口: 味's on the left, 古's at the bottom.
        self.assertIsNone(self.slots("味", "古"))

    def test_an_element_only_deep_in_one_tree_is_not_a_shared_slot(self):
        # 口: on the left of 味, and inside 或 (right/-) in 域.
        self.assertIsNone(self.slots("味", "域"))

    def test_iki_and_kan_are_not_reached(self):
        # The brief hoped 或 and 咸 would link them: 或 sits on the right of 域, 咸 on the top of
        # 感, so the slots differ, and neither is a kanji any whole-character source covers.
        self.assertIsNone(self.slots("域", "感"))
        self.assertIsNone(self.between("similar_slot_part", "域", "感"))

    # Look-alike parts in the same slot.
    def test_gin_and_rei_have_look_alike_parts_on_the_right(self):
        via = self.between("similar_slot_part", "吟", "冷")
        self.assertEqual([(v["a_element"], v["b_element"], v["path"]) for v in via],
                         [("今", "令", "right")])
        self.assertEqual(via[0]["found_by"], ["shape_neighbour"])
        a, b = sorted((IDS["吟"], IDS["冷"]))
        self.assertEqual(self.relations[("similar_slot_part", a, b)].sources,
                         ("kanjium_lookalikes", "kanjivg", "wanikani"))

    def test_similar_parts_are_between_elements_that_are_kanji_or_listed(self):
        pairs = {(p["a"], p["b"]): p for p in self.result.similar_parts}
        self.assertEqual(sorted(pairs), [("今", "令"), ("咸", "或"), ("扌", "木"), ("貝", "頁")])
        self.assertEqual(pairs[("貝", "頁")]["evidence"]["found_by"], ["visually_similar"])
        self.assertEqual(pairs[("貝", "頁")]["sources"], ["wanikani"])

    # The reviewed list of look-alike parts (curated/look_alike_parts.json).
    def test_a_listed_pair_reaches_kanji_whose_parts_are_not_kanji(self):
        # 或 and 咸 are on the right of 域 and 減, and on top of 惑 and 感: the brief's 域/感 is
        # still two slots apart, but each is now linked to a kanji with the other part.
        for x, y, a_part, path in (("域", "減", "或", "right"), ("惑", "感", "或", "top")):
            via = self.between("similar_slot_part", x, y)
            self.assertEqual([(v["path"], v["found_by"]) for v in via],
                             [(path, ["curated_parts"])], (x, y))
        self.assertIsNone(self.between("similar_slot_part", "域", "感"))
        part = next(p for p in self.result.similar_parts if (p["a"], p["b"]) == ("咸", "或"))
        self.assertEqual((part["evidence"]["a_subject"], part["evidence"]["b_subject"],
                          part["sources"]), (None, None, ["curated_parts"]))
        self.assertEqual(part["evidence"]["curated_parts"],
                         {"note": "the brief's pair", "example": ["域", "減"]})

    def test_the_listed_example_is_linked(self):
        via = self.between("similar_slot_part", "折", "析")
        self.assertEqual([(v["a_element"], v["b_element"], v["path"]) for v in via],
                         [("扌", "木", "left")])
        # They also share 斤 on the right.
        self.assertEqual(self.slots("折", "析"), [("斤", "right", 1)])

    def test_a_listed_pair_that_does_not_hold_is_left_out_and_noted(self):
        left_out = self.notes.as_dict()["listed_look_alike_parts_left_out"]["examples"]
        self.assertEqual(left_out, [
            {"parts": ["或", "咸"],
             "problem": "the example does not have the two parts in one slot"},
            {"parts": ["礻", "衤"], "problem": "no WaniKani kanji has 礻 or 衤"}])

    # The tables.
    def test_a_split_element_is_one_row_with_its_stroke_runs(self):
        rows = [r for r in self.result.layout if r["subject"] == IDS["域"]]
        self.assertEqual([(r["element"], r["path"]) for r in rows[:3]],
                         [("土", "left"), ("或", "right"), ("戈", "right/-")])
        self.assertEqual((rows[2]["strokes"], rows[2]["parts"]), ([[4, 4], [9, 11]], [1, 2]))
        self.assertEqual(rows[0]["strokes"], [[1, 3]])

    def test_unnamed_groups_keep_their_place_in_the_path(self):
        rows = [r for r in self.result.layout if r["subject"] == IDS["領"]]
        self.assertIn((None, "left/bottom"), [(r["element"], r["path"]) for r in rows])
        self.assertIn(("卩", "left/bottom/-"), [(r["element"], r["path"]) for r in rows])

    def test_element_counts_and_links(self):
        elements = {e["element"]: e for e in self.result.elements}
        # 頁 is in 領 and 頭 (and is its own kanji here, but a kanji is not its own element).
        self.assertEqual((elements["頁"]["in_kanji"], elements["頁"]["in_kanji_top_level"],
                          elements["頁"]["kanji"]), (2, 2, IDS["頁"]))
        # 口 is in 域, 敵, 頭, 感, 味, 古, 吟, 減 and 惑; at the top level only in 味 (left),
        # 古 (bottom) and 吟 (left).
        self.assertEqual((elements["口"]["in_kanji"], elements["口"]["in_kanji_top_level"]),
                         (9, 3))
        self.assertIsNone(elements["口"]["kanji"])

    def test_a_kanji_kanjivg_lacks_is_noted(self):
        self.assertEqual(self.notes.as_dict()["kanji_not_in_kanjivg"]["examples"],
                         [[999, "𪚥"]])


if __name__ == "__main__":
    unittest.main()



def _kanji(sid, ch):
    return Subject(id=sid, type="kanji", level=1, characters=ch, meanings=(Meaning(ch, "primary"),))


class Strokes(unittest.TestCase):
    """T6.1: each stroke as KanjiVG draws it (terrain/layout.py `flatten`, `stroke_rows`)."""

    def test_a_path_is_flattened_in_its_viewbox_and_ends_where_it_ends(self):
        # 十's second stroke as KanjiVG draws it: three curves, ending at 52.22+2.2+0-0.19+... by hand
        # (54.42, 17.89), then (54.23, 91.30), then (54.15, 99.38)
        d = "M52.22,11.63c1.4,1.4,2.2,3.96,2.2,6.26c0,1.13-0.03,51.22-0.19,73.41c-0.03,3.96-0.06,6.83-0.08,8.08"
        pts = layout.flatten(d, steps=4)
        self.assertEqual(len(pts), 1 + 3 * 4)
        self.assertEqual(pts[0], [52.2, 11.6])
        self.assertEqual(pts[4], [54.4, 17.9])
        self.assertEqual(pts[8], [54.2, 91.3])
        self.assertAlmostEqual(pts[-1][0], 54.15, delta=0.051)
        self.assertEqual(pts[-1][1], 99.4)

    def test_relative_and_absolute_lines_and_smooth_curves(self):
        self.assertEqual(layout.flatten("M10,10L20,10l0,5H5v-5z"),
                         [[10, 10], [20, 10], [20, 15], [5, 15], [5, 10], [10, 10]])
        # S reflects the last control point: the second curve mirrors the first, below the line
        self.assertEqual(layout.flatten("M0,0C0,10,10,10,10,0S20,-10,20,0", steps=2),
                         [[0, 0], [5, 7.5], [10, 0], [15, -7.5], [20, 0]])

    def test_an_unknown_command_is_an_error_not_a_skip(self):
        with self.assertRaises(ValueError):
            layout.flatten("M0,0A5,5,0,0,1,10,10")

    def test_rows_are_every_stroke_of_every_wanikani_kanji_in_order(self):
        from tests import fixture_kanjivg_strokes as fs
        subjects = [_kanji(1, "二"), _kanji(2, "人"),
                    Subject(id=3, type="radical", level=1, characters="大", meanings=(Meaning("big", "primary"),))]
        rows = layout.stroke_rows(subjects, fs.strokes())
        self.assertEqual([(r["subject"], r["stroke"], r["type"]) for r in rows],
                         [(1, 1, "㇐"), (1, 2, "㇐"), (2, 1, "㇒"), (2, 2, "㇏")])
        self.assertTrue(all(r["path"].startswith("M") and len(r["points"]) > 2 for r in rows))

    def test_a_kanji_numbered_out_of_order_is_left_out_and_noted(self):
        notes = rel.Notes()
        rows = layout.stroke_rows([_kanji(1, "二")], {"二": [(1, "㇐", "M0,0L1,1"), (3, "㇐", "M0,0L1,1")]}, notes)
        self.assertEqual(rows, [])
        self.assertIn("kanjivg_strokes_not_numbered_in_order", notes.as_dict())
