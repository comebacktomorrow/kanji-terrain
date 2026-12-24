"""String rules. The meaning rules mirror the fork's AnswerChecker, so that "the same answer"
means here what it means on the device (ios/AnswerChecker.swift: normalizedString and
distanceTolerance; ios/Extensions/NSString+LevenshteinDistance.m for the distance).
"""

import math
import unicodedata

# Named in the file's meta table, so a change of rule is visible in a diff.
MEANING_RULE = "tsurukame-answerchecker-meaning-v1"


def _is_swift_whitespace(ch):
    # Swift's CharacterSet.whitespaces: Unicode general category Zs, plus tab.
    return ch == "\t" or unicodedata.category(ch) == "Zs"


def normalize_meaning(text):
    """AnswerChecker.normalizedString for a meaning: trim, lowercase, '-' to a space, and drop
    '.', an apostrophe and '/'."""
    start, end = 0, len(text)
    while start < end and _is_swift_whitespace(text[start]):
        start += 1
    while end > start and _is_swift_whitespace(text[end - 1]):
        end -= 1
    s = text[start:end].lower()
    return s.replace("-", " ").replace(".", "").replace("'", "").replace("/", "")


def typo_tolerance(normalized):
    """AnswerChecker.distanceTolerance: how many edits the checker forgives against a meaning."""
    n = len(normalized)
    if n <= 3:
        return 0
    if n <= 5:
        return 1
    if n <= 7:
        return 2
    return int(2 + math.floor(n / 7))


def _utf16_units(s):
    data = s.encode("utf-16-le")
    return [int.from_bytes(data[k:k + 2], "little") for k in range(0, len(data), 2)]


def checker_distance(meaning, answer):
    """The fork's -[NSString levenshteinDistanceTo:], line for line: Levenshtein plus the
    adjacent transposition step (optimal string alignment, so "from"/"form" is one edit), over
    UTF-16 code units, with `meaning` as the receiver as AnswerChecker calls it."""
    s, o = _utf16_units(meaning), _utf16_units(answer)
    if not s:
        return len(o)
    if not o:
        return len(s)
    n, m = len(s) + 1, len(o) + 1
    d = [0] * (n * m)
    for k in range(n):
        d[k] = k
    for k in range(m):
        d[k * n] = k
    for i in range(1, n):
        for j in range(1, m):
            cost = 0 if s[i - 1] == o[j - 1] else 1
            d[j * n + i] = min(d[(j - 1) * n + i] + 1, d[j * n + i - 1] + 1,
                               d[(j - 1) * n + i - 1] + cost)
            if i > 1 and j > 1 and s[i - 1] == o[j - 2] and s[i - 2] == o[j - 1]:
                d[j * n + i] = min(d[j * n + i], d[(j - 2) * n + i - 2] + cost)
    return d[n * m - 1]


def within_typo_tolerance(answer, meaning):
    """Would the checker accept `answer` as a typo of `meaning`? Both already normalized.

    AnswerChecker measures the tolerance on the meaning in Swift Characters; meanings are
    ASCII, where Characters, code points and UTF-16 units all count the same.
    """
    return checker_distance(meaning, answer) <= typo_tolerance(meaning)


def _utf16_length(s):
    return len(s.encode("utf-16-le")) // 2


def checker_accepts(answer, accepted, blacklisted=()):
    """Would the fork mark `answer` right, by WaniKani's lists alone? All three normalized. The
    fork's order (ios/AnswerChecker.swift, checkAnswer's meaning branch): an exact blacklisted
    meaning is wrong, whatever it is near; an exact accepted meaning is right; then one within
    the typo tolerance of an accepted meaning is right too, as a near miss. The device also
    accepts the learner's own synonyms, which are not WaniKani's, and so not here."""
    if answer in blacklisted:
        return False
    if answer in accepted:
        return True
    n = _utf16_length(answer)
    # The distance is at least the difference in length, so most meanings need no table.
    return any(abs(_utf16_length(m) - n) <= typo_tolerance(m) and within_typo_tolerance(answer, m)
               for m in sorted(accepted))


def katakana_to_hiragana(text):
    """Katakana letters to their hiragana, as the checker compares readings. ー stays ー."""
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def normalize_reading(text):
    return katakana_to_hiragana(text)


def is_hiragana(ch):
    return "ぁ" <= ch <= "ゟ"


def split_okurigana(characters):
    """Split a word's characters into everything up to its last non-hiragana character, and
    the trailing hiragana run: 交ぜる -> (交, ぜる), 落ち着く -> (落ち着, く)."""
    i = len(characters)
    while i > 0 and is_hiragana(characters[i - 1]):
        i -= 1
    return characters[:i], characters[i:]
