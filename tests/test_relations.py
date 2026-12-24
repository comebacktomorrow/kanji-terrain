"""BRIEF.md §6 T1's facts, as tests on the hand-built fixture (tests/fixture_subjects.py)."""

import dataclasses
import unittest
from itertools import combinations

from terrain import build
from terrain import relations as rel
from terrain.wanikani import Reading, Subject
from tests import fixture_sources, fixture_subjects

LISTED = build.load_curated()["pairs"]

# Subject ids, named.
KANJI_UE, KANJI_SHITA, KANJI_GAI, KANJI_MI, KANJI_MATSU, KANJI_KYO = (
    20440, 20450, 20580, 20760, 20770, 21410)
RADICAL_MI, RADICAL_STROKE, RADICAL_TOE = 20310, 20010, 20070
AGERU, AGARU, NOBORU, SAGARU, SAGERU = 21750, 21760, 21770, 21790, 21800
ORIRU, KUDARU = 22930, 22940
MAZERU, MAJIRU, MAJIWARU = 21930, 22200, 22210
KYO_AGARU, KYO_AGERU = 22470, 22570
GAIJIN, HAZURERU, HAZUSU = 21860, 21880, 22910
DASU, DERU, DEKAKERU = 21820, 21830, 22820
KOERU, KOSU = 22590, 22620


class FixtureCase(unittest.TestCase):
    """Derives the fixture's relations once per class. Holds no tests itself."""

    @classmethod
    def setUpClass(cls):
        cls.subjects = fixture_subjects.everything()
        cls.by_id = {s.id: s for s in cls.subjects}
        cls.relations, cls.notes = rel.derive(cls.subjects, LISTED,
                                              fixture_sources.WIKTIONARY_PAIRS)
        cls.index = {r.key: r for r in cls.relations}

    def get(self, rtype, a, b):
        return self.index.get((rtype, a, b))

    def between(self, x, y):
        """Every relation between two subjects, in either direction."""
        return {r.type for r in self.relations if {r.a, r.b} == {x, y}}


class T1Facts(FixtureCase):
    # 交ぜる (21930) transitive / 交じる (22200) intransitive, and 交ぜる accepts a bare "To Mix".

    def test_mazeru_and_majiru_are_a_transitivity_pair(self):
        r = self.get("transitivity_pair", MAZERU, MAJIRU)
        self.assertIsNotNone(r)
        self.assertEqual((r.evidence["transitive"], r.evidence["intransitive"]), (MAZERU, MAJIRU))
        self.assertEqual((r.evidence["kanji_part"], r.evidence["stems"]), ("交", ["ま"]))
        self.assertEqual((r.evidence["a"]["okurigana"], r.evidence["b"]["okurigana"]),
                         ("ぜる", "じる"))
        self.assertEqual(r.dimension, "word_family")
        self.assertFalse(r.directed)

    def test_the_bare_to_mix_on_mazeru_makes_its_slip_unobservable_but_agaru_catches_its_own(self):
        # 交ぜる accepts the valency-neutral "To Mix", and neither list rejects the other's
        # answers: nothing anticipates a 交ぜる/交じる confusion. 挙がる, by contrast, rejects
        # "To Raise", so the same kind of slip is caught there (semantic doc §32.7).
        self.assertIn(("To Mix", "auxiliary_whitelist"),
                      [(m.text, m.type) for m in self.by_id[MAZERU].meanings])
        self.assertNotIn("anticipated_confusion", self.between(MAZERU, MAJIRU))
        self.assertNotIn("shared_meaning", self.between(MAZERU, MAJIRU))
        self.assertIsNotNone(self.get("anticipated_confusion", KYO_AGARU, KYO_AGERU))

    # 挙がる (22470) blacklists "To Raise", which 挙げる (22570) accepts.

    def test_agaru_blacklists_to_raise_which_ageru_accepts(self):
        r = self.get("anticipated_confusion", KYO_AGARU, KYO_AGERU)
        self.assertTrue(r.directed)
        self.assertEqual(r.dimension, "answer_list")
        [entry] = r.evidence["entries"]
        self.assertEqual(entry["blacklisted"], "To Raise")
        self.assertEqual(entry["accepted_as"], [{"text": "To Raise",
                                                 "type": "auxiliary_whitelist"}])
        self.assertFalse(r.evidence["reciprocal"])
        self.assertIsNone(self.get("anticipated_confusion", KYO_AGERU, KYO_AGARU))
        self.assertEqual(r.evidence["also"], ["shared_kanji", "sounds_alike", "transitivity_pair"])

    # 外す (22910) blacklists "To Come Off", 外れる (21880)'s primary meaning.

    def test_hazusu_blacklists_the_primary_meaning_of_hazureru(self):
        r = self.get("anticipated_confusion", HAZUSU, HAZURERU)
        [entry] = r.evidence["entries"]
        self.assertEqual(entry["blacklisted"], "To Come Off")
        self.assertEqual(entry["accepted_as"], [{"text": "To Come Off", "type": "primary"}])

    # 下げる (21800) blacklists "To Raise"; 上げる (21750) blacklists "To Lower Something".

    def test_sageru_and_ageru_anticipate_each_other(self):
        down = self.get("anticipated_confusion", SAGERU, AGERU)
        up = self.get("anticipated_confusion", AGERU, SAGERU)
        self.assertEqual([e["blacklisted"] for e in down.evidence["entries"]],
                         ["To Raise", "To Raise Something"])
        self.assertEqual([e["blacklisted"] for e in up.evidence["entries"]],
                         ["To Lower Something"])
        self.assertTrue(down.evidence["reciprocal"] and up.evidence["reciprocal"])
        # Different kanji and different readings, a kana apart (さげる, あげる): only the sound
        # relates them otherwise.
        self.assertEqual(down.evidence["also"], ["sounds_alike"])

    # 下りる (22930) and 下る (22940) share both "To Go Down" and "To Descend": a relation, but no
    # meaning-axis confusion is observable between them.

    def test_oriru_and_kudaru_share_their_meanings(self):
        r = self.get("shared_meaning", ORIRU, KUDARU)
        shared = [v["meaning"] for v in r.evidence["via"]]
        self.assertIn("to go down", shared)
        self.assertIn("to descend", shared)
        # 下りる accepts every meaning 下る has, so no answer right for 下る is ever wrong on
        # 下りる. The other way, only 下りる's extra meanings (To Get Off) could show one.
        self.assertTrue(r.evidence["a_accepts_all_of_b"])
        self.assertFalse(r.evidence["b_accepts_all_of_a"])
        self.assertEqual(self.between(ORIRU, KUDARU), {"shared_kanji", "shared_meaning"})

    # 外 (20580) has 30 amalgamations.

    def test_gai_is_in_thirty_words_and_every_pair_of_them_is_kept(self):
        words = [r.a for r in self.relations if r.type == "has_component" and r.b == KANJI_GAI]
        self.assertEqual(len(words), 30)
        for r in self.relations:
            if r.type == "has_component" and r.b == KANJI_GAI:
                self.assertEqual(r.evidence["component_of_count"], 30)
        # A hub is recorded, not capped: all 435 pairs, each saying how big the group was.
        for x, y in combinations(sorted(words), 2):
            r = self.get("shared_kanji", x, y)
            self.assertIn({"subject": KANJI_GAI, "group_size": 30}, r.evidence["via"])

    # 未 (20760) and 末 (20770) share the component 20310.

    def test_mi_and_matsu_share_the_component_134_and_look_alike(self):
        r = self.get("shared_component", KANJI_MI, KANJI_MATSU)
        self.assertEqual([v["subject"] for v in r.evidence["via"]], [RADICAL_MI])
        v = self.get("visually_similar", KANJI_MI, KANJI_MATSU)
        self.assertEqual(v.evidence["listed_by"], [{"subject": KANJI_MI, "position": 0},
                                                   {"subject": KANJI_MATSU, "position": 0}])


class WhatTheRulesKeepApart(FixtureCase):
    def test_sageru_pairs_with_sagaru_not_with_oriru_or_kudaru(self):
        self.assertIsNotNone(self.get("transitivity_pair", SAGARU, SAGERU))
        self.assertEqual(self.get("transitivity_pair", SAGARU, SAGERU).evidence["stems"], ["さ"])
        self.assertIsNone(self.get("transitivity_pair", SAGERU, ORIRU))
        self.assertIsNone(self.get("transitivity_pair", SAGERU, KUDARU))

    def test_ageru_pairs_with_agaru_not_with_noboru(self):
        self.assertIsNotNone(self.get("transitivity_pair", AGERU, AGARU))
        self.assertIsNone(self.get("transitivity_pair", AGERU, NOBORU))

    def test_majiwaru_is_family_of_majiru_but_not_its_valency_partner(self):
        # Both intransitive, and the stems differ (まじ-, ま-).
        # まじる and まじわる are a kana apart, so they also sound alike.
        self.assertEqual(self.between(MAJIRU, MAJIWARU), {"shared_kanji", "sounds_alike"})

    def test_a_spelling_guard_is_kept_and_said_to_be_one(self):
        # 外す blacklists "To Mix", two edits from its own "To Miss", which is within the
        # checker's tolerance for seven characters: it would otherwise have been taken as a typo. It is also 交ぜる's meaning, so the relation exists,
        # but nothing else relates 外す and 交ぜる, and the evidence says why it is there.
        r = self.get("anticipated_confusion", HAZUSU, MAZERU)
        [entry] = r.evidence["entries"]
        self.assertEqual(entry["within_typo_tolerance_of"], ["To Miss"])
        self.assertEqual(r.evidence["also"], [])

    def test_shared_reading_says_which_reading_on_each_side(self):
        r = self.get("shared_reading", KANJI_UE, KANJI_KYO)
        [via] = r.evidence["via"]
        self.assertEqual(via["reading"], "あ")
        self.assertEqual(via["a"], [{"primary": False, "type": "kunyomi"}])
        words = self.get("shared_reading", AGERU, KYO_AGERU)
        self.assertEqual([v["reading"] for v in words.evidence["via"]], ["あげる"])
        self.assertEqual(words.evidence["via"][0]["a"], [{"primary": True, "type": None}])

    def test_component_positions_follow_the_word(self):
        self.assertEqual(self.get("has_component", GAIJIN, KANJI_GAI).evidence["position"], 0)
        self.assertEqual(self.get("has_component", GAIJIN, 20420).evidence["position"], 1)

    def test_ue_and_shita_share_two_radicals(self):
        r = self.get("shared_component", KANJI_UE, KANJI_SHITA)
        self.assertEqual([v["subject"] for v in r.evidence["via"]],
                         [RADICAL_STROKE, RADICAL_TOE])


class SoundsAlike(FixtureCase):
    """D31: words whose readings are one kana apart, gated on how the kana changed."""

    def test_a_changed_consonant_with_the_vowel_kept(self):
        r = self.get("sounds_alike", AGERU, SAGERU)
        self.assertEqual(r.dimension, "phonological")
        self.assertFalse(r.directed)
        self.assertEqual(r.evidence["via"], [{"a": "あげる", "b": "さげる", "change": "consonant",
                                              "position": 0}])

    def test_a_changed_vowel_with_the_consonant_kept(self):
        r = self.get("sounds_alike", MAZERU, MAJIRU)
        self.assertEqual(r.evidence["via"], [{"a": "まぜる", "b": "まじる", "change": "vowel",
                                              "position": 1}])

    def test_an_extra_kana(self):
        r = self.get("sounds_alike", MAJIRU, MAJIWARU)
        self.assertEqual(r.evidence["via"], [{"a": "まじる", "b": "まじわる", "change": "extra_kana",
                                              "position": 2}])

    def test_the_hub_counts(self):
        r = self.get("sounds_alike", AGERU, SAGERU)
        count = {i: 0 for i in (AGERU, SAGERU)}
        for x in self.relations:
            if x.type == "sounds_alike":
                for i in count:
                    count[i] += i in (x.a, x.b)
        self.assertEqual((r.evidence["a_count"], r.evidence["b_count"]),
                         (count[AGERU], count[SAGERU]))

    def test_a_shared_reading_is_not_a_sound_alike(self):
        # 上げる and 挙げる are both あげる: shared_reading holds that.
        self.assertIsNone(self.get("sounds_alike", AGERU, KYO_AGERU))

    def test_only_words(self):
        kinds = {self.by_id[i].type for r in self.relations if r.type == "sounds_alike"
                 for i in (r.a, r.b)}
        self.assertEqual(kinds, {"vocabulary"})


class KanaChange(unittest.TestCase):
    """The gate, on readings alone."""

    def test_changes_that_pass(self):
        self.assertEqual(rel.kana_change("もとめる", "みとめる"), ("vowel", 0))
        self.assertEqual(rel.kana_change("そうごう", "とうごう"), ("consonant", 0))
        self.assertEqual(rel.kana_change("じざい", "じせい"), ("vowel", 1))  # voicing aside
        self.assertEqual(rel.kana_change("よういん", "ようい"), ("extra_kana", 3))

    def test_changes_that_do_not(self):
        self.assertIsNone(rel.kana_change("つげる", "さげる"))  # neither consonant nor vowel kept
        self.assertIsNone(rel.kana_change("かんじ", "かいじ"))  # ん has no vowel
        self.assertIsNone(rel.kana_change("もとめる", "みとまる"))  # two kana

    def test_length_and_voicing_alone_share_a_skeleton(self):
        self.assertEqual(rel.sound_skeleton("とうさん"), rel.sound_skeleton("とざん"))
        self.assertEqual(rel.sound_skeleton("がっこう"), rel.sound_skeleton("かこ"))
        self.assertNotEqual(rel.sound_skeleton("もとめる"), rel.sound_skeleton("みとめる"))


class WhoFoundAPair(FixtureCase):
    """Transitivity pairs name every source that supports them (found_by, sources)."""

    def pair(self, x, y):
        return self.get("transitivity_pair", min(x, y), max(x, y))

    def test_the_stem_rule_alone(self):
        r = self.pair(MAZERU, MAJIRU)
        self.assertEqual(r.evidence["found_by"], ["shared_stem"])
        self.assertEqual(r.sources, ("wanikani",))
        self.assertEqual(r.evidence["wiktionary"], [])

    def test_the_stem_rule_and_wiktionary(self):
        r = self.pair(AGERU, AGARU)
        self.assertEqual(r.evidence["found_by"], ["shared_stem", "wiktionary"])
        self.assertEqual(r.sources, ("wanikani", "wiktionary"))
        self.assertEqual(r.evidence["wiktionary"], [{"page": "あげる", "revid": 102}])

    def test_the_reviewed_list_and_wiktionary(self):
        r = self.pair(DASU, DERU)
        self.assertEqual(r.evidence["found_by"], ["curated", "wiktionary"])
        self.assertEqual(r.sources, ("curated", "wanikani", "wiktionary"))
        self.assertEqual(r.evidence["stems"], [])
        self.assertEqual((r.evidence["transitive"], r.evidence["intransitive"]), (DASU, DERU))
        self.assertEqual((r.evidence["a"]["readings"], r.evidence["b"]["readings"]),
                         (["だす"], ["でる"]))

    def test_wiktionary_alone_where_wanikani_tags_both_transitive(self):
        # WaniKani tags 越す and 越える both transitive, so no rule over its tags can pair them.
        # The roles are Wiktionary's; WaniKani's tags stay beside them in `valency`.
        r = self.pair(KOSU, KOERU)
        self.assertEqual(r.evidence["found_by"], ["wiktionary"])
        self.assertEqual((r.evidence["transitive"], r.evidence["intransitive"]), (KOSU, KOERU))
        self.assertEqual((r.evidence["a"]["valency"], r.evidence["b"]["valency"]),
                         (["transitive"], ["transitive"]))
        self.assertEqual(r.evidence["kanji_part"], "越")

    def test_only_the_japanese_section_is_read(self):
        # The fixture's 下げる page puts {{ja-vp|下げる|下りる}} in its English section.
        self.assertIsNone(self.pair(SAGERU, ORIRU))

    def test_a_wiktionary_pair_outside_wanikani_is_noted(self):
        outside = self.notes.as_dict()["wiktionary_pair_outside_wanikani"]["examples"]
        self.assertIn(["教える", "教わる"], outside)

    def test_dekakeru_is_left_alone_and_still_reported(self):
        self.assertIsNone(self.pair(DASU, DEKAKERU))
        candidates = self.notes.as_dict()["transitivity_candidate_without_shared_stem"]
        self.assertIn([DASU, "出す", DEKAKERU, "出かける"], candidates["examples"])
        self.assertNotIn([DASU, "出す", DERU, "出る"], candidates["examples"], "found by others")

    def test_listed_pairs_missing_from_the_cache_are_named(self):
        left_out = self.notes.as_dict()["listed_transitivity_pair_left_out"]["examples"]
        self.assertIn(["入れる", "入る", "not in the cache"], left_out)

    def test_a_listed_pair_wanikani_no_longer_bears_out_is_left_out(self):
        changed = [dataclasses.replace(s, parts_of_speech=("intransitive_verb", "godan_verb"))
                   if s.id == DASU else s for s in fixture_subjects.core()]
        relations, notes = rel.derive(changed, LISTED)
        self.assertFalse(any(r.key == ("transitivity_pair", DASU, DERU) for r in relations))
        self.assertIn(["出す", "出る", "WaniKani's valency tags no longer say so"],
                      notes.as_dict()["listed_transitivity_pair_left_out"]["examples"])

    def test_a_listed_pair_the_rule_also_finds_names_both(self):
        listed = [{"transitive": "交ぜる", "intransitive": "交じる"}]
        relations, notes = rel.derive(fixture_subjects.core(), listed)
        [r] = [r for r in relations if r.key == ("transitivity_pair", MAZERU, MAJIRU)]
        self.assertEqual(r.evidence["found_by"], ["curated", "shared_stem"])
        self.assertNotIn("listed_transitivity_pair_left_out", notes.as_dict())


class ProductiveForms(unittest.TestCase):
    """A pair whose one word is the other's regular passive or causative is marked."""

    def verb(self, sid, characters, reading, *pos):
        return Subject(id=sid, type="vocabulary", level=1, characters=characters,
                       readings=(Reading(reading, True, None),), parts_of_speech=pos)

    def test_godan_passive_and_causative(self):
        yobu = self.verb(1, "呼ぶ", "よぶ", "transitive_verb", "godan_verb")
        yobareru = self.verb(2, "呼ばれる", "よばれる", "intransitive_verb", "ichidan_verb")
        matsu = self.verb(3, "待つ", "まつ", "intransitive_verb", "godan_verb")
        mataseru = self.verb(4, "待たせる", "またせる", "transitive_verb", "ichidan_verb")
        self.assertEqual(rel._productive_form(yobu, yobareru), {"subject": 2, "form": "passive"})
        self.assertEqual(rel._productive_form(mataseru, matsu),
                         {"subject": 4, "form": "causative"})

    def test_ichidan_forms_and_a_lexical_pair(self):
        miru = self.verb(1, "見る", "みる", "transitive_verb", "ichidan_verb")
        mirareru = self.verb(2, "見られる", "みられる", "intransitive_verb", "ichidan_verb")
        miseru = self.verb(3, "見せる", "みせる", "transitive_verb", "ichidan_verb")
        self.assertEqual(rel._productive_form(miru, mirareru), {"subject": 2, "form": "passive"})
        # 見せる is a word of its own, not 見る's causative (見させる).
        self.assertIsNone(rel._productive_form(miru, miseru))

    def test_the_fixture_pairs_are_not_voice_forms(self):
        relations, _ = rel.derive(fixture_subjects.core(), LISTED,
                                  fixture_sources.WIKTIONARY_PAIRS)
        for r in relations:
            if r.type == "transitivity_pair":
                self.assertIsNone(r.evidence["productive_form"], r.key)


class Twins(FixtureCase):
    """T3a: subjects of different types written with the same characters."""

    def test_a_twin_is_the_same_characters_in_another_type(self):
        twins = [r for r in self.relations if r.type == "twin"]
        self.assertTrue(twins)
        for r in twins:
            a, b = self.by_id[r.a], self.by_id[r.b]
            self.assertEqual(a.characters, b.characters, r.key)
            self.assertNotEqual(a.type, b.type, r.key)
            self.assertEqual((r.dimension, r.directed), ("identity", False))

    def test_which_meanings_twins_share_and_which_way_it_shows(self):
        # Radical 二 and kanji 二 accept the same answers; kanji 人 accepts more than radical 人.
        self.assertEqual(self.get("twin", 20040, 20410).evidence,
                         {"shared_meanings": ["two"], "a_accepts_all_of_b": True,
                          "b_accepts_all_of_a": True,
                          "a_accepts_all_of_b_within_tolerance": True,
                          "b_accepts_all_of_a_within_tolerance": True})
        person = self.get("twin", 20060, 20420).evidence
        self.assertEqual((person["a_accepts_all_of_b"], person["b_accepts_all_of_a"]),
                         (False, True))

    def test_twins_can_share_no_meaning_at_all(self):
        # WaniKani names the radical 未 for its mnemonic, not as the kanji's meaning.
        self.assertEqual(self.get("twin", RADICAL_MI, KANJI_MI).evidence["shared_meanings"], [])

    def test_a_word_and_its_one_kanji_are_twins(self):
        self.assertIsNotNone(self.get("twin", KANJI_UE, 21740))  # kanji 上, word 上
        self.assertIsNotNone(self.get("has_component", 21740, KANJI_UE))


class ToleranceFlags(unittest.TestCase):
    """T4a.1: beside each exact coverage flag, the device's answer, typo tolerance included."""

    def subject(self, id, stype, characters, *meanings, blacklisted=()):
        from terrain.wanikani import Meaning
        return Subject(id=id, type=stype, level=1, characters=characters,
                       meanings=tuple(Meaning(m, "primary" if i == 0 else "secondary")
                                      for i, m in enumerate(meanings))
                       + tuple(Meaning(m, "blacklist") for m in blacklisted))

    def evidence(self, subjects, rtype, a, b):
        relations, _ = rel.derive(subjects)
        return next(r.evidence for r in relations if r.key == (rtype, a, b))

    def test_shared_meaning_says_what_the_device_would_accept(self):
        # Both take "door"; 1 takes "gate" and 2 "gates", a near miss of each other.
        e = self.evidence([self.subject(1, "kanji", "一", "Door", "Gate"),
                           self.subject(2, "kanji", "二", "Door", "Gates")],
                          "shared_meaning", 1, 2)
        self.assertEqual((e["a_accepts_all_of_b"], e["a_accepts_all_of_b_within_tolerance"]),
                         (False, True))
        self.assertEqual((e["b_accepts_all_of_a"], e["b_accepts_all_of_a_within_tolerance"]),
                         (False, True))

    def test_a_blacklisted_near_miss_is_not_accepted(self):
        e = self.evidence([self.subject(1, "kanji", "一", "Door", "Gate", blacklisted=("Gates",)),
                           self.subject(2, "kanji", "二", "Door", "Gates")],
                          "shared_meaning", 1, 2)
        self.assertFalse(e["a_accepts_all_of_b_within_tolerance"])
        self.assertTrue(e["b_accepts_all_of_a_within_tolerance"])

    def test_twins_carry_the_same_flags(self):
        # Radical 門 takes "Gate", kanji 門 "Gate" and "Gates".
        e = self.evidence([self.subject(1, "radical", "門", "Gate"),
                           self.subject(2, "kanji", "門", "Gate", "Gates")],
                          "twin", 1, 2)
        self.assertEqual((e["a_accepts_all_of_b"], e["a_accepts_all_of_b_within_tolerance"]),
                         (False, True))
        self.assertEqual((e["b_accepts_all_of_a"], e["b_accepts_all_of_a_within_tolerance"]),
                         (True, True))


class Shape(FixtureCase):
    def test_no_score_anywhere(self):
        banned = {"score", "strength", "weight", "confidence", "similarity", "probability"}

        def keys(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield k
                    yield from keys(v)
            elif isinstance(value, list):
                for v in value:
                    yield from keys(v)

        for r in self.relations:
            self.assertFalse(banned & set(keys(r.evidence)), r.key)
            for v in r.evidence.values():
                self.assertNotIsInstance(v, float, r.key)

    def test_every_relation_has_a_dimension_type_evidence_and_sources(self):
        for r in self.relations:
            self.assertIn(r.dimension, rel.DIMENSIONS)
            self.assertIn(r.type, rel.TYPES)
            self.assertTrue(r.evidence)
            if r.type == "transitivity_pair":
                named = {"curated": "curated", "wiktionary": "wiktionary"}
                expected = {"wanikani"} | {named[f] for f in r.evidence["found_by"] if f in named}
                self.assertEqual(r.sources, tuple(sorted(expected)), r.key)
            else:
                self.assertEqual(r.sources, ("wanikani",), r.key)

    def test_symmetric_relations_are_stored_once_with_a_below_b(self):
        for r in self.relations:
            if not r.directed:
                self.assertLess(r.a, r.b, r.key)
        self.assertEqual(len(self.index), len(self.relations))

    def test_derivation_does_not_depend_on_input_order(self):
        again, _ = rel.derive(list(reversed(self.subjects)), list(reversed(LISTED)),
                              list(reversed(fixture_sources.WIKTIONARY_PAIRS)))
        self.assertEqual(again, self.relations)


class TheComponentGraphTrustsComponentLists(unittest.TestCase):
    def test_a_stale_amalgamation_list_is_noted_and_not_used(self):
        subjects = fixture_subjects.core()
        # Make radical 20310 claim 未's neighbour 夫 (21190), which does not list it as a component.
        subjects = [dataclasses.replace(s, amalgamations=s.amalgamations + (21190,))
                    if s.id == RADICAL_MI else s for s in subjects]
        relations, notes = rel.derive(subjects)
        stale = notes.as_dict()["amalgamations_disagree_with_components"]["examples"]
        self.assertEqual(stale, [{"subject": RADICAL_MI, "only_in_amalgamations": [21190],
                                  "only_in_components": []}])
        self.assertFalse(any(r.type == "has_component" and (r.a, r.b) == (21190, RADICAL_MI)
                             for r in relations))


if __name__ == "__main__":
    unittest.main()
