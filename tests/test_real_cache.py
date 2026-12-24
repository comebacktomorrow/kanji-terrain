"""BRIEF.md §6's facts against David's real scrubbed cache. Skipped where it is absent; the T2
and T3 facts also need the pinned datasets (python3 -m terrain fetch). `bin/build --api` runs
them against WaniKani's current subjects instead (tests/support.py, REAL_INPUT), and reports a
failure there without stopping: WaniKani edits its content.

The same cases are tested on the made-up subjects in test_relations.py, test_alignment.py and
test_wider.py; this is the check that WaniKani's data still has them.
"""

import unittest
from collections import Counter

from terrain import build
from terrain import relations as rel
from terrain import sources
from tests.support import REAL_WHERE, real_available, real_read


def pinned_inputs():
    """The real reviewed list and pinned datasets, or None where they have not been fetched."""
    try:
        return build.load_inputs()
    except sources.SourceError:
        return None


@unittest.skipUnless(real_available(), f"no subjects at {REAL_WHERE}")
class RealCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = real_read()
        cls.inputs = pinned_inputs()
        cls.assembly = None
        if cls.inputs:
            cls.assembly = build.assemble(cls.read, REAL_WHERE, inputs=cls.inputs)
            cls.relations, cls.notes = cls.assembly.relations, cls.assembly.notes
        else:
            cls.relations, cls.notes = rel.derive(cls.read.subjects,
                                                  build.load_curated()["pairs"])
        cls.index = {r.key: r for r in cls.relations}
        cls.ids = {(s.type, s.characters): s.id for s in cls.read.subjects}

    def get(self, rtype, a, b):
        return self.index.get((rtype, a, b))

    def between(self, rtype, kind, x, y):
        """The relation of `rtype` between two subjects named by kind and characters."""
        a, b = sorted((self.ids[(kind, x)], self.ids[(kind, y)]))
        return self.get(rtype, a, b)

    def directed(self, rtype, x, y):
        """The relation of `rtype` from the word `x` to the word `y`."""
        return self.get(rtype, self.ids[("vocabulary", x)], self.ids[("vocabulary", y)])

    def need_datasets(self):
        if not self.inputs:
            self.skipTest("the pinned datasets have not been fetched")

    def test_mazeru_majiru(self):
        r = self.between("transitivity_pair", "vocabulary", "交ぜる", "交じる")
        self.assertEqual((r.evidence["transitive"], r.evidence["intransitive"]), (self.ids[("vocabulary", "交ぜる")], self.ids[("vocabulary", "交じる")]))

    def test_agaru_ageru(self):
        entries = self.directed("anticipated_confusion", "挙がる", "挙げる").evidence["entries"]
        self.assertEqual(len(entries), 1)

    def test_hazusu_hazureru(self):
        [entry] = self.directed("anticipated_confusion", "外す", "外れる").evidence["entries"]
        self.assertEqual([a["type"] for a in entry["accepted_as"]], ["primary"])

    def test_sageru_ageru_both_ways(self):
        self.assertTrue(self.directed("anticipated_confusion", "下げる", "上げる").evidence["reciprocal"])
        self.assertTrue(self.directed("anticipated_confusion", "上げる", "下げる").evidence["reciprocal"])

    def test_oriru_kudaru(self):
        r = self.between("shared_meaning", "vocabulary", "下りる", "下る")
        self.assertGreaterEqual(len(r.evidence["via"]), 2)

    def test_gai_thirty(self):
        self.assertEqual(sum(1 for r in self.relations
                             if r.type == "has_component" and r.b == self.ids[("kanji", "外")]), 30)

    def test_mi_matsu(self):
        r = self.between("shared_component", "kanji", "未", "末")
        self.assertIn(self.ids[("radical", "未")], [v["subject"] for v in r.evidence["via"]])

    def test_every_listed_transitivity_pair_is_borne_out(self):
        for pair in (("出す", "出る"), ("入れる", "入る"), ("消す", "消える")):
            transitive, intransitive = (self.ids[("vocabulary", w)] for w in pair)
            r = self.get("transitivity_pair", min(transitive, intransitive),
                         max(transitive, intransitive))
            self.assertIn("curated", r.evidence["found_by"])
            self.assertEqual(r.evidence["transitive"], transitive)
        self.assertNotIn("listed_transitivity_pair_left_out", self.notes.as_dict())

    def test_wiktionary_agrees_with_wanikani_on_every_role(self):
        if not self.inputs:
            self.skipTest("the pinned Wiktionary snapshot has not been fetched")
        self.assertNotIn("transitivity_sources_disagree_on_roles", self.notes.as_dict())
        found_by = {tuple(r.evidence["found_by"]) for r in self.relations
                    if r.type == "transitivity_pair"}
        self.assertIn(("shared_stem", "wiktionary"), found_by)
        # 出す/出る and 消す/消える are in Wiktionary; 入れる/入る (はいる) is not: it pairs
        # 入れる with 入る read いる.
        self.assertEqual(self.between("transitivity_pair", "vocabulary", "出す", "出る").evidence["found_by"],
                         ["curated", "wiktionary"])
        self.assertEqual(self.between("transitivity_pair", "vocabulary", "入る", "入れる").evidence["found_by"],
                         ["curated"])

    def test_the_reading_alignment(self):
        if not self.inputs:
            self.skipTest("the pinned JMdict datasets have not been fetched")
        from terrain import alignment
        words, segments = alignment.align(self.read.subjects, self.inputs.furigana,
                                          self.inputs.jmdict_tags, rel.Notes())
        aligned = sum(w["aligned"] for w in words)
        self.assertGreater(aligned / len(words), 0.98)
        word = lambda characters: self.ids[("vocabulary", characters)]
        by = {(s["subject"], s["reading"], s["position"]): s for s in segments}
        self.assertEqual(by[(word("手紙"), "てがみ", 1)]["changes"], ["rendaku"])
        self.assertEqual(by[(word("学校"), "がっこう", 0)]["changes"], ["sokuon"])
        words = {(w["subject"], w["reading"]): w for w in words}
        self.assertIn("jukujikun", words[(word("大人"), "おとな")]["irregular"])
        self.assertEqual(words[(word("可愛い"), "かわいい")]["irregular"], ["ateji"])  # unaligned

    def test_every_type_is_found(self):
        self.need_datasets()
        counts = Counter(r.type for r in self.relations)
        self.assertEqual(set(counts), set(rel.TYPES))

    def test_pa_and_tabi_look_alike_by_open_data(self):
        # TAXONOMY.md §11a: 派 answered たば, from 旅's たび. WaniKani's list for 派 names only 脈;
        # Yencken's two measures both place 旅 among 派's ten nearest.
        self.need_datasets()
        r = self.between("shape_neighbour", "kanji", "派", "旅")
        self.assertLessEqual({"yencken_stroke_edit", "yencken_yeh_li"}, set(r.evidence["found_by"]))
        self.assertIsNone(self.between("visually_similar", "kanji", "派", "旅"))

    def test_mi_and_matsu_by_every_visual_source_but_one(self):
        self.need_datasets()
        r = self.between("shape_neighbour", "kanji", "未", "末")
        self.assertEqual(r.evidence["yencken_stroke_edit"]["similarity"], 1.0)
        self.assertLessEqual({"kanjium_lookalikes", "kanjidist_transport", "yencken_yeh_li"},
                             set(r.evidence["found_by"]))

    def test_one_word_many_spellings(self):
        self.need_datasets()
        self.assertEqual(self.between("same_word", "vocabulary", "上る", "登る")
                         .evidence["found_by"], ["jmdict", "wordnet"])
        self.assertEqual(self.between("same_word", "vocabulary", "上げる", "挙げる")
                         .evidence["found_by"], ["wordnet"])
        self.assertIsNotNone(self.between("alternative_kanji", "kanji", "見", "観"))
        self.assertIsNotNone(self.between("alternative_kanji", "kanji", "聞", "聴"))

    def test_semantic_relations(self):
        self.need_datasets()
        self.assertIn("jmdict", self.between("antonym", "vocabulary", "入る", "出る")
                      .evidence["found_by"])
        self.assertIn("kanjium_antonyms", self.between("antonym", "kanji", "上", "下")
                      .evidence["found_by"])
        self.assertIn("kanjium_synonyms", self.between("near_synonym", "kanji", "早", "速")
                      .evidence["found_by"])

    def test_twins(self):
        # 得 is the twin terrain-fit found the exception to: the kanji and the word share an
        # answer, and each accepts answers the other does not.
        r = self.get("twin", self.ids[("kanji", "得")], self.ids[("vocabulary", "得")])
        self.assertTrue(r.evidence["shared_meanings"])
        self.assertEqual((r.evidence["a_accepts_all_of_b"], r.evidence["b_accepts_all_of_a"]),
                         (False, False))
        self.assertIsNotNone(self.get("twin", self.ids[("radical", "口")],
                                      self.ids[("kanji", "口")]))

    def test_the_coverage_flags_within_tolerance(self):
        # terrain-fit REPORT-3 §1: kanji 門 also takes a plural radical 門 does not. The exact flag
        # says the radical does not accept all of the kanji's answers; the device would.
        e = self.get("twin", self.ids[("radical", "門")], self.ids[("kanji", "門")]).evidence
        self.assertEqual((e["a_accepts_all_of_b"], e["a_accepts_all_of_b_within_tolerance"]),
                         (False, True))

    def test_reading_agreement_on_shared_kanji(self):
        self.need_datasets()
        te = self.ids[("kanji", "手")]
        for other, agreement in (("相手", "same"), ("助手", "other")):
            r = self.between("shared_kanji", "vocabulary", "手紙", other)
            [v] = [v for v in r.evidence["via"] if v["subject"] == te]
            self.assertEqual(v["reading_agreement"], agreement, other)

    def english(self, kind, characters):
        sid = self.ids[(kind, characters)]
        return [d for d in self.assembly.dictionary_meanings if d["subject"] == sid]

    def test_dictionary_english_says_what_the_dictionaries_say(self):
        # practice-sink TAXONOMY.md §11b-c: David typed "roughly" for 約 and "attain" for 得.
        self.need_datasets()
        yaku = [d["normalized"] for d in self.english("vocabulary", "約")]
        self.assertIn("approximately", yaku)
        self.assertNotIn("roughly", yaku)  # JMdict gives "roughly" to 大体
        self.assertIn("roughly", [d["normalized"] for d in self.english("vocabulary", "大体")])
        self.assertIn("to attain", [d["normalized"] for d in self.english("vocabulary", "得る")])
        toku = [d["normalized"] for d in self.english("kanji", "得")]
        self.assertEqual((toku[:2], "attain" in toku), (["gain", "get"], False))
        self.assertEqual({d["lookup"] for d in self.english("vocabulary", "放送する")}, {"core"})
        # 上る, 登る and 昇る share an entry; "to be promoted" is 昇る's alone.
        self.assertNotIn("to be promoted",
                         [d["normalized"] for d in self.english("vocabulary", "上る")])

    def test_every_meaning_has_its_vector(self):
        self.need_datasets()
        texts = {m["normalized"] for m in self.assembly.subject_meanings}
        self.assertEqual({v["text"] for v in self.assembly.meaning_vectors}, texts)
        self.assertNotIn("meaning_without_a_vector", self.notes.as_dict())

    def test_close_meaning_joins_territory_and_region(self):
        # TAXONOMY.md §11c: 領 answered "region", 域's meaning, three times; nothing linked them.
        self.need_datasets()
        r = self.between("close_meaning", "kanji", "領", "域")
        self.assertIsNotNone(r, "no close_meaning between 領 and 域")
        # Which of their meanings are nearest is the model's call.
        accepted = {m["normalized"]: m["subject"] for m in self.assembly.subject_meanings
                    if m["accepted"] and m["subject"] in (r.a, r.b)}
        self.assertEqual(accepted[r.evidence["a_meaning"]], r.a)
        self.assertEqual(accepted[r.evidence["b_meaning"]], r.b)

    def test_where_the_parts_sit(self):
        # BRIEF.md T6's table, and the cases made to fail, on WaniKani's kanji and KanjiVG.
        self.need_datasets()

        def slots(rtype, x, y):
            r = self.between(rtype, "kanji", x, y)
            return r and [(v.get("element") or (v["a_element"], v["b_element"]), v["path"])
                          for v in r.evidence["via"]]

        self.assertEqual(slots("same_slot_part", "域", "地"), [("土", "left")])
        self.assertEqual(slots("same_slot_part", "敵", "枚"), [("攵", "right")])
        self.assertEqual(slots("same_slot_part", "領", "頭"), [("頁", "right")])
        for x, y in (("域", "両"), ("味", "古"), ("味", "域"), ("域", "感")):
            self.assertIsNone(slots("same_slot_part", x, y), (x, y))
        self.assertEqual(slots("similar_slot_part", "吟", "冷"), [(("令", "今"), "right")])
        # 或 and 咸 are not WaniKani kanji, and sit in different slots: 域/感 is not reached.
        self.assertIsNone(slots("similar_slot_part", "域", "感"))
        # The reviewed list of look-alike parts: every entry holds, and reaches kanji whose parts
        # are not kanji.
        self.assertNotIn("listed_look_alike_parts_left_out", self.notes.as_dict())
        for x, y, parts, path in (("域", "減", {"或", "咸"}, "right"),
                                  ("惑", "感", {"或", "咸"}, "top"),
                                  ("住", "往", {"亻", "彳"}, "left")):
            self.assertEqual([(set(e), p) for e, p in slots("similar_slot_part", x, y)],
                             [(parts, path)], (x, y))
        # KanjiVG has every WaniKani kanji, and the layout holds nothing else.
        kanji_ids = {s.id for s in self.read.subjects if s.type == "kanji"}
        self.assertLessEqual({r["subject"] for r in self.assembly.layout}, kanji_ids)
        self.assertEqual(self.assembly.kanjivg_coverage,
                         {"covered": len(kanji_ids), "not_covered": 0})

    # T7: the atlas, as cut and pinned (atlas/README.md), and as this build places into it.

    def atlas(self):
        """(the cut, and this build's positions, members and regions, keyed by map)."""
        self.need_datasets()
        if self.inputs.atlas is None:
            self.skipTest("no atlas is pinned")
        cls = type(self)
        if getattr(cls, "_atlas", None) is None:
            a = self.assembly
            cls._atlas = (self.inputs.atlas,
                          {(p["map"], p["subject"]): p for p in a.atlas_positions},
                          {(m["map"], m["subject"]): m["region"] for m in a.atlas_members},
                          {(r["map"], r["region"]): r for r in a.atlas_regions})
        return cls._atlas

    def region_at(self, name, sid, level):
        _, _, members, regions = self.atlas()
        region = members[(name, sid)]
        while regions[(name, region)]["level"] > level:
            region = regions[(name, region)]["parent"]
        return region if regions[(name, region)]["level"] == level else None

    def nearest_share(self, name, x, y):
        """The share of the map's other subjects nearer x than y is: how far out y is."""
        _, positions, _, _ = self.atlas()
        here = (positions[(name, x)]["x"], positions[(name, x)]["y"])

        def far(sid):
            p = positions[(name, sid)]
            return (p["x"] - here[0]) ** 2 + (p["y"] - here[1]) ** 2

        others = [sid for (m, sid) in positions if m == name and sid != x]
        return sum(1 for sid in others if far(sid) < far(y)) / len(others)

    def test_the_atlas_places_every_subject_on_every_map_at_every_level(self):
        cut, positions, members, regions = self.atlas()
        ids = {s.id for s in self.read.subjects}
        for name, m in cut.maps.items():
            self.assertEqual({sid for (n, sid) in positions if n == name}, ids, name)
            levels = [v["level"] for v in m.levels]
            for sid in ids:
                self.assertEqual(regions[(name, members[(name, sid)])]["level"], levels[-1])
                self.assertTrue(all(self.region_at(name, sid, lv) for lv in levels), (name, sid))
            # No two subjects share a point: none closer than the cut's gap.
            gap = m.recipe["layout"]["separation"]["gap"]
            cells = {}
            for (n, sid), p in positions.items():
                if n == name:
                    cells.setdefault((int(p["x"] // gap), int(p["y"] // gap)), []).append(p)
            for (cx, cy), ps in cells.items():
                near = [q for i in (-1, 0, 1) for j in (-1, 0, 1)
                        for q in cells.get((cx + i, cy + j), ())]
                for p in ps:
                    self.assertFalse(any(q is not p and (q["x"] - p["x"]) ** 2
                                         + (q["y"] - p["y"]) ** 2 < gap * gap * (1 - 1e-9)
                                         for q in near), (name, p["subject"]))

    def test_the_atlas_regions_nest(self):
        cut, _, _, regions = self.atlas()
        for name, m in cut.maps.items():
            published = [v["level"] for v in m.levels]
            children = {}
            for (n, region), r in regions.items():
                if n != name:
                    continue
                if r["parent"] is None:
                    self.assertEqual(r["level"], published[0])
                else:
                    parent = regions[(name, r["parent"])]
                    self.assertEqual(published.index(parent["level"]) + 1,
                                     published.index(r["level"]))
                    children.setdefault(r["parent"], []).append(r["members"])
            for parent, sizes in children.items():
                self.assertEqual(regions[(name, parent)]["members"], sum(sizes), (name, parent))

    def test_the_cut_positions_are_kept(self):
        cut, positions, members, _ = self.atlas()
        for (name, sid), p in positions.items():
            if not p["placed"]:
                self.assertEqual((p["x"], p["y"]), cut.maps[name].positions[sid])
                self.assertEqual(members[(name, sid)], cut.maps[name].members[sid])

    def test_each_published_level_earns_its_place(self):
        cut, _, _, _ = self.atlas()
        self.assertEqual({name: [v["name"] for v in m.levels] for name, m in cut.maps.items()},
                         {"meaning": ["broad", "middle", "fine"], "shape": ["middle", "fine"],
                          "graph": ["broad", "middle", "fine"]})
        for name, m in cut.maps.items():
            for figures in m.recipe["regions"]["levels"]:
                self.assertTrue(figures["earns_its_place"], (name, figures["level"]))
                self.assertGreater(figures["alike"], figures["random_groups"]["highest"])
                self.assertEqual(figures["loose"], [])
        # T7.2: 24, 96 and 320 on meaning and graph (David's counts); shape keeps 64 and 260.
        self.assertEqual({name: [f["regions"] for f in m.recipe["regions"]["levels"]]
                          for name, m in cut.maps.items()},
                         {"meaning": [24, 96, 320], "graph": [24, 96, 320], "shape": [64, 260]})
        # And on those two every region is one piece on the map, crossing at most a bridge between
        # islands; the touching pairs between regions are kept as borders.
        for name in ("meaning", "graph"):
            m = cut.maps[name]
            for figures in m.recipe["regions"]["levels"]:
                self.assertEqual(figures["regions_in_more_than_one_piece_with_the_bridges"], 0,
                                 (name, figures["level"]))
            self.assertTrue(m.recipe["regions"]["touching"])
            self.assertTrue(m.borders, name)
        # shape's broad level has one region of 2,610 subjects no more alike than a random group
        # (T7.1-REPORT.md).
        [broad] = cut.maps["shape"].recipe["regions"]["not_published"]
        self.assertEqual((broad["regions"], broad["earns_its_place"]), (16, False))
        if cut.version == "atlas-1e57d760d12d":
            self.assertEqual(broad["worst_region"]["members"], 2610)

    def together(self, name, level, *sids):
        """All in one region at `level` (never, if the map does not publish that level)."""
        found = {self.region_at(name, sid, level) for sid in sids}
        return None not in found and len(found) == 1

    def test_the_atlas_cases_on_meaning(self):
        # BRIEF.md T7.1's cases: T7's, rewritten where the cut showed them to be the prototype's
        # picture's.
        cut, _, _, _ = self.atlas()
        k = {c: self.ids[("kanji", c)] for c in "犬牛魚領域"}
        w = {c: self.ids[("vocabulary", c)] for c in ("交じる", "交ぜる", "混ぜる", "理論")}
        self.assertLess(self.nearest_share("meaning", k["領"], k["域"]), 0.01)
        self.assertLess(self.nearest_share("meaning", k["域"], k["領"]), 0.01)
        self.assertLess(self.nearest_share("meaning", k["犬"], k["魚"]), 0.03)
        self.assertTrue(self.together("meaning", 3, w["交じる"], w["交ぜる"], w["混ぜる"]))
        self.assertTrue(self.together("meaning", 2, k["犬"], k["牛"]))
        self.assertTrue(self.together("meaning", 1, k["犬"], k["牛"]))
        # T7.1's one failing case holds since T7.2's cut: 犬, 牛 and 魚 share the broad region
        # ("horse, meat, salt"), 魚 in its own middle one ("salt, fish, turtle").
        self.assertTrue(self.together("meaning", 1, k["犬"], k["牛"], k["魚"]))
        self.assertFalse(self.together("meaning", 2, k["犬"], k["魚"]))
        for level in (1, 2, 3):
            for animal in "犬牛魚":
                self.assertFalse(self.together("meaning", level, w["理論"], k[animal]),
                                 (level, animal))
        for name in ("meaning", "shape"):
            for level in [v["level"] for v in cut.maps[name].levels]:
                self.assertFalse(self.together(name, level, k["領"], k["犬"]), (name, level))

    def test_the_atlas_cases_on_shape(self):
        # No region case on shape (BRIEF.md T7.1). A word goes with the community of one of its
        # kanji: 人数 and 住人 with 人's, 人形 with 形's (T7-REPORT.md said each went with its
        # other kanji; only 人形 does). 敵 and 枚 are joined where it counts, in relation.
        self.atlas()
        k = {c: self.ids[("kanji", c)] for c in "人数形住"}
        w = {c: self.ids[("vocabulary", c)] for c in ("人数", "人形", "住人")}
        self.assertTrue(self.together("shape", 3, w["人数"], k["人"]))
        self.assertTrue(self.together("shape", 3, w["住人"], k["人"]))
        self.assertTrue(self.together("shape", 3, w["人形"], k["形"]))
        self.assertFalse(self.together("shape", 3, w["人数"], k["数"]))
        self.assertFalse(self.together("shape", 3, w["住人"], k["住"]))
        r = self.between("same_slot_part", "kanji", "敵", "枚")
        self.assertIn(("攵", "right"), [(v["element"], v["path"]) for v in r.evidence["via"]])

    def test_placing_a_cut_subject_as_if_new_mostly_puts_it_back(self):
        import random
        from terrain import atlas
        cut, _, _, _ = self.atlas()
        if cut.version != "atlas-1e57d760d12d":
            self.skipTest(f"the figures below are atlas-1e57d760d12d's, not {cut.version}'s")
        # Measured on 1,000 a map (T7.2-REPORT.md, `python -m atlas review`, atlas-1e57d760d12d
        # and T7.2's placement): 86%, 77% and 81% back in their own fine region. Checked here on
        # 200, with room for the sample. (T7.1's atlas: 82%, 74% and 94%, on 260 fine regions.)
        floor = {"meaning": 0.77, "shape": 0.65, "graph": 0.72}
        for name, m in cut.maps.items():
            ids = sorted(set(m.positions) & {s.id for s in self.read.subjects})
            sample = random.Random(20260928).sample(ids, 200)
            found = atlas.leave_one_out(cut, name, self.read.subjects, self.relations,
                                        self.inputs.embeddings, sample)
            back = sum(1 for sid, f in found.items() if f and f[0] == m.members[sid])
            self.assertGreaterEqual(back / len(sample), floor[name], name)

    def test_phonetic_series_and_parts_of_speech(self):
        self.need_datasets()
        r = self.between("phonetic_series", "kanji", "清", "晴")
        self.assertEqual((r.evidence["phonetic"], r.evidence["shared_onyomi"]), ("青", ["せい"]))
        r = self.get("part_of_speech_pair", self.ids[("vocabulary", "決定")],
                     self.ids[("vocabulary", "決定する")])
        self.assertEqual(r.evidence["ending"], "する")


if __name__ == "__main__":
    unittest.main()
