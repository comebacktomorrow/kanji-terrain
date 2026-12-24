import unittest

from terrain.text import (checker_accepts, checker_distance, katakana_to_hiragana,
                          normalize_meaning, split_okurigana, typo_tolerance,
                          within_typo_tolerance)


class MeaningRulesMirrorTheChecker(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_meaning("  To Come-Off.\t"), "to come off")
        self.assertEqual(normalize_meaning("Don't"), "dont")
        self.assertEqual(normalize_meaning("And/Or"), "andor")
        self.assertEqual(normalize_meaning("To  Mix"), "to  mix", "inner spaces are kept")
        self.assertEqual(normalize_meaning(" ¥1,000　"), "¥1,000", "Zs is whitespace")

    def test_distance_counts_an_adjacent_swap_as_one_edit(self):
        # The fork's distance is Levenshtein plus transposition (optimal string alignment).
        self.assertEqual(checker_distance("form", "from"), 1)
        self.assertEqual(checker_distance("barb", "bark"), 1)
        self.assertEqual(checker_distance("to rise", "to raise"), 1)
        self.assertEqual(checker_distance("kitten", "sitting"), 3)
        self.assertEqual(checker_distance("", "abc"), 3)
        self.assertEqual(checker_distance("abc", ""), 3)
        self.assertEqual(checker_distance("same", "same"), 0)

    def test_tolerance_steps(self):
        lengths = {1: 0, 3: 0, 4: 1, 5: 1, 6: 2, 7: 2, 8: 3, 13: 3, 14: 4, 17: 4, 21: 5}
        for n, tolerance in lengths.items():
            with self.subTest(n=n):
                self.assertEqual(typo_tolerance("x" * n), tolerance)

    def test_within_tolerance_is_measured_on_the_meaning(self):
        self.assertTrue(within_typo_tolerance("to mix", "to miss"))
        self.assertTrue(within_typo_tolerance("bark", "barb"))
        self.assertFalse(within_typo_tolerance("cat", "car"), "three letters allow no edit")


class TheDevicesMeaningCheck(unittest.TestCase):
    """checker_accepts: blacklist first, then exact, then within tolerance (T4a.1). The cases are
    terrain-fit round 3's, where its reference checker and the exact flags disagreed."""

    def test_a_near_miss_is_accepted(self):
        self.assertTrue(checker_accepts("gates", {"gate"}))
        self.assertTrue(checker_accepts("neighbourhood", {"neighborhood"}))
        self.assertTrue(checker_accepts("previously", {"previous"}))
        self.assertTrue(checker_accepts("distant", {"distance"}))
        self.assertTrue(checker_accepts("one hundred million", {"1 hundred million"}))
        self.assertFalse(checker_accepts("region", {"territory"}))

    def test_the_tolerance_is_the_accepted_meanings_so_acceptance_is_one_way(self):
        self.assertTrue(checker_accepts("cat", {"cats"}))
        self.assertFalse(checker_accepts("cats", {"cat"}), "three letters allow no edit")

    def test_an_exact_blacklisted_meaning_is_wrong_whatever_it_is_near(self):
        # WaniKani's own guard: radical 亅 takes "Barb" and blacklists "Bark".
        self.assertFalse(checker_accepts("bark", {"barb"}, {"bark"}))
        self.assertTrue(checker_accepts("bark", {"barb"}), "without the guard it is a typo")
        self.assertFalse(checker_accepts("bark", {"bark"}, {"bark"}), "the blacklist is first")


class Kana(unittest.TestCase):
    def test_katakana_reads_as_hiragana(self):
        self.assertEqual(katakana_to_hiragana("アメリカじん"), "あめりかじん")
        self.assertEqual(katakana_to_hiragana("ビーだま"), "びーだま", "ー stays")
        self.assertEqual(katakana_to_hiragana("ヴ"), "ゔ")

    def test_okurigana_is_the_trailing_hiragana(self):
        self.assertEqual(split_okurigana("交ぜる"), ("交", "ぜる"))
        self.assertEqual(split_okurigana("落ち着く"), ("落ち着", "く"))
        self.assertEqual(split_okurigana("外"), ("外", ""))
        self.assertEqual(split_okurigana("する"), ("", "する"))


if __name__ == "__main__":
    unittest.main()
