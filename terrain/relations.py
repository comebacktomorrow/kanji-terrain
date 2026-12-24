"""T1: relations harvested from WaniKani's own subject data, with no external source.

Each relation is one row: two subjects, a type, the type's dimension, whether it is directed,
the evidence for it, and the sources that said so. Symmetric relations are stored once, with
a < b. Nothing is scored: the evidence says what was found, and how many other subjects share
the thing the pair shares (`group_size`), so that a consumer can down-weight a hub such as 人
rather than the build silently capping it.

FORMAT.md is the contract for every type and evidence key defined here.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from .wanikani import FORK_PARTS_OF_SPEECH
from .text import (checker_accepts, normalize_meaning, normalize_reading, split_okurigana,
                   within_typo_tolerance)

WANIKANI = "wanikani"
CURATED = "curated"
WIKTIONARY = "wiktionary"

# type -> (dimension, directed)
TYPES = {
    "has_component": ("component", True),
    "shared_component": ("component", False),
    "shared_kanji": ("word_family", False),
    "transitivity_pair": ("word_family", False),
    "visually_similar": ("visual", False),
    "shared_reading": ("phonological", False),
    "shared_meaning": ("answer_list", False),
    "anticipated_confusion": ("answer_list", True),
    # T3 (wider.py): sources beyond WaniKani, still between WaniKani subjects
    "same_word": ("lexical", False),
    "alternative_kanji": ("lexical", False),
    "see_also": ("lexical", False),
    "part_of_speech_pair": ("word_family", True),
    "antonym": ("semantic", False),
    "near_synonym": ("semantic", False),
    "shape_neighbour": ("visual", False),
    "phonetic_series": ("phonological", False),
    # T3a: asked for by the first consumer (BRIEF.md), from WaniKani's data alone
    "twin": ("identity", False),
    # T4a (embeddings.py): WaniKani's English, measured by a pinned embedding model
    "close_meaning": ("answer_list", False),
    # T6 (layout.py): where the parts sit, by KanjiVG
    "same_slot_part": ("visual", False),
    "similar_slot_part": ("visual", False),
    # D31 (terrain-fit round 6): words a kana apart, from WaniKani's readings alone
    "sounds_alike": ("phonological", False),
}
DIMENSIONS = tuple(sorted({d for d, _ in TYPES.values()}))

TRANSITIVE, INTRANSITIVE = "transitive_verb", "intransitive_verb"
VALENCY_NAMES = {TRANSITIVE: "transitive", INTRANSITIVE: "intransitive"}


@dataclass(frozen=True)
class Relation:
    a: int
    b: int
    type: str
    evidence: dict
    sources: tuple = (WANIKANI,)

    @property
    def dimension(self):
        return TYPES[self.type][0]

    @property
    def directed(self):
        return TYPES[self.type][1]

    @property
    def key(self):
        return (self.type, self.a, self.b)


def _pair(x, y):
    return (x, y) if x < y else (y, x)


def _sorted_unique(dicts):
    """Drop repeats and fix the order, so evidence does not depend on WaniKani's list order."""
    by_text = {json.dumps(d, sort_keys=True, ensure_ascii=False): d for d in dicts}
    return [by_text[k] for k in sorted(by_text)]


class Notes:
    """What the build noticed in the data and did not turn into relations. It goes to the
    manifest, never into the terrain file: it describes the build, not kanji."""

    def __init__(self):
        self.counts = defaultdict(int)
        self.examples = defaultdict(list)

    def add(self, kind, example=None, limit=30):
        self.counts[kind] += 1
        if example is not None and len(self.examples[kind]) < limit:
            self.examples[kind].append(example)

    def as_dict(self):
        return {kind: {"count": self.counts[kind], "examples": self.examples.get(kind, [])}
                for kind in sorted(self.counts)}


class MeaningCheck:
    """The device's meaning check (text.checker_accepts) on each subject's WaniKani lists,
    remembered per subject and answer. The `_within_tolerance` flags and `close_meaning`'s
    acceptance flags follow it (BRIEF.md T4a.1)."""

    def __init__(self, subjects):
        self.accepted = {s.id: frozenset(normalize_meaning(m.text) for m in s.meanings
                                         if m.accepted) for s in subjects}
        self.blacklisted = {s.id: frozenset(normalize_meaning(m.text) for m in s.meanings
                                            if not m.accepted) for s in subjects}
        self._memo = {}

    def accepts(self, subject, answer):
        """Would `subject` mark the normalized `answer` right?"""
        key = (subject, answer)
        if key not in self._memo:
            self._memo[key] = checker_accepts(answer, self.accepted[subject],
                                              self.blacklisted[subject])
        return self._memo[key]

    def accepts_all(self, a, b):
        """Would a mark every one of b's accepted meanings right?"""
        return all(self.accepts(a, m) for m in sorted(self.accepted[b]))


class Index:
    def __init__(self, subjects, notes):
        self.subjects = sorted(subjects, key=lambda s: s.id)
        self.by_id = {s.id: s for s in self.subjects}
        if len(self.by_id) != len(self.subjects):
            raise ValueError("duplicate subject ids")
        self.notes = notes
        self.meaning_check = MeaningCheck(self.subjects)
        # The component graph comes from component_subject_ids, the list each subject keeps of
        # its own parts. WaniKani's amalgamation lists are meant to be its inverse, but go stale
        # when a subject is re-decomposed (a radical keeps listing kanji that no longer use
        # it), so they are compared, never used.
        self.components = {}  # id -> [(position in WaniKani's list, component id)]
        self.component_of = defaultdict(list)  # component id -> ids of subjects using it
        for s in self.subjects:
            parts = []
            for position, c in enumerate(s.components):
                if c == s.id or c not in self.by_id or c in (p for _, p in parts):
                    notes.add("component_dangling_self_or_repeated", [s.id, c])
                    continue
                parts.append((position, c))
                self.component_of[c].append(s.id)
            self.components[s.id] = parts
        for s in self.subjects:
            listed = set(s.amalgamations)
            inverse = set(self.component_of.get(s.id, ()))
            if listed != inverse:
                notes.add("amalgamations_disagree_with_components", {
                    "subject": s.id,
                    "only_in_amalgamations": sorted(listed - inverse),
                    "only_in_components": sorted(inverse - listed),
                })


def has_component(ix):
    """a has b among its components: a radical in a kanji, or a kanji in a word."""
    out = []
    for s in ix.subjects:
        for position, c in ix.components[s.id]:
            out.append(Relation(s.id, c, "has_component", {
                "position": position,
                "component_of_count": len(ix.component_of[c]),
            }))
    return out


def _shared_via(ix, member_types, rtype):
    """Pairs of subjects of `member_types` with a component in common: each shared component,
    and how many such subjects have it (the hub count)."""
    via = defaultdict(list)
    for c in sorted(ix.component_of):
        members = [m for m in ix.component_of[c] if ix.by_id[m].type in member_types]
        for x, y in combinations(members, 2):
            via[(x, y)].append({"subject": c, "group_size": len(members)})
    return [Relation(a, b, rtype, {"via": v}) for (a, b), v in via.items()]


def shared_component(ix):
    return _shared_via(ix, {"kanji"}, "shared_component")


def shared_kanji(ix):
    # A word's components are its kanji.
    return _shared_via(ix, {"vocabulary", "kana_vocabulary"}, "shared_kanji")


def _stems(subject, okurigana):
    """stem -> the readings it came from: each reading ending in the okurigana, without it."""
    stems = defaultdict(list)
    for r in subject.readings:
        reading = normalize_reading(r.text)
        if len(reading) > len(okurigana) and reading.endswith(okurigana):
            stems[reading[:-len(okurigana)]].append(reading)
    return stems


def _readings(subject):
    return {normalize_reading(r.text) for r in subject.readings}


def _verb_side(subject, okurigana, readings):
    return {
        "okurigana": okurigana,
        "readings": sorted(readings),
        "valency": sorted(VALENCY_NAMES[p] for p in subject.parts_of_speech
                          if p in VALENCY_NAMES),
    }


# The a-row kana a godan verb's ending becomes before -れる and -せる (呼ぶ → 呼ばれる).
A_ROW = {"う": "わ", "く": "か", "ぐ": "が", "す": "さ", "つ": "た", "ぬ": "な", "ぶ": "ば",
         "む": "ま", "る": "ら"}


def _productive_forms(subject):
    """form -> {(characters, reading)}: a verb's regular passive and causative, built the way
    the grammar builds them (呼ぶ: 呼ばれる, 呼ばせる; 見る: 見られる, 見させる)."""
    forms = defaultdict(set)
    word, pos = subject.characters or "", subject.parts_of_speech
    for reading in _readings(subject):
        if "godan_verb" in pos and reading[-1:] in A_ROW and word.endswith(reading[-1]):
            a = A_ROW[reading[-1]]
            forms["passive"].add((word[:-1] + a + "れる", reading[:-1] + a + "れる"))
            forms["causative"].add((word[:-1] + a + "せる", reading[:-1] + a + "せる"))
        if "ichidan_verb" in pos and word.endswith("る") and reading.endswith("る"):
            forms["passive"].add((word[:-1] + "られる", reading[:-1] + "られる"))
            forms["causative"].add((word[:-1] + "させる", reading[:-1] + "させる"))
    return forms


def _productive_form(x, y):
    """Is one word of the pair the other's regular passive or causative? Such a pair differs
    in voice rather than in the verb (呼ぶ/呼ばれる, 待つ/待たせる): kept, and marked."""
    for base, derived in ((x, y), (y, x)):
        own = {(derived.characters, r) for r in _readings(derived)}
        for form, made in sorted(_productive_forms(base).items()):
            if own & made:
                return {"subject": derived.id, "form": form}
    return None


def _listed_pair(words, entry):
    """The two words a pair of curated/transitivity.json names, and None; or None and why the pair
    does not hold in WaniKani's data. `words` is every vocabulary subject by its characters."""
    named = [words.get(entry["transitive"], []), words.get(entry["intransitive"], [])]
    if any(len(found) != 1 for found in named):
        return None, ("not in the cache" if not all(named) else "more than one word is written so")
    transitive, intransitive = (found[0] for found in named)
    if len({split_okurigana(s.characters)[0] for s in (transitive, intransitive)}) != 1:
        return None, "not the same kanji"
    if (TRANSITIVE not in transitive.parts_of_speech
            or INTRANSITIVE not in intransitive.parts_of_speech):
        return None, "WaniKani's valency tags no longer say so"
    return (transitive.id, intransitive.id), None


def transitivity_pairs(ix, listed=(), wiktionary=()):
    """Pairs of words that differ in valency, with who says so (`found_by`):

    - `shared_stem`: the same kanji and the same stem, one word tagged transitive and the other
      intransitive by WaniKani: 交ぜる/交じる (ま-), 上げる/上がる (あ-). The stem is what keeps
      下げる apart from 下りる and 下る (さ-, お-, くだ-).
    - `curated`: curated/transitivity.json, for pairs whose kanji reading changes (出す/出る).
      No rule over readings finds those: each stem is a kun reading of the kanji, exactly as
      with 下げる/下りる. Each entry is checked against WaniKani's data here.
    - `wiktionary`: English Wiktionary's {{ja-vp}}, where it names two WaniKani words.

    The roles come from whoever found the pair; `productive_form` marks a pair whose one word
    is the other's regular passive or causative.
    """
    found = defaultdict(lambda: {"by": set(), "roles": set(), "stems": [], "stem_readings": {},
                                 "pages": []})
    verbs = defaultdict(list)  # kanji part -> [(subject, valency, okurigana)]
    for s in ix.subjects:
        valency = {p for p in s.parts_of_speech if p in VALENCY_NAMES}
        if s.type != "vocabulary" or not valency or not s.characters:
            continue
        kanji_part, okurigana = split_okurigana(s.characters)
        if not kanji_part or not okurigana:
            ix.notes.add("verb_without_okurigana", s.id)
            continue
        verbs[kanji_part].append((s, valency, okurigana))
    without_stem = []
    for kanji_part in sorted(verbs):
        for (x, vx, ox), (y, vy, oy) in combinations(verbs[kanji_part], 2):
            valency_of = {x.id: vx, y.id: vy}
            roles = [(t, i) for t, i in ((x.id, y.id), (y.id, x.id))
                     if TRANSITIVE in valency_of[t] and INTRANSITIVE in valency_of[i]]
            if not roles:
                continue
            stems_of = {x.id: _stems(x, ox), y.id: _stems(y, oy)}
            stems = sorted(set(stems_of[x.id]) & set(stems_of[y.id]))
            if not stems:
                without_stem.append((x, y))
                continue
            entry = found[_pair(x.id, y.id)]
            entry["by"].add("shared_stem")
            if len(roles) == 1:  # both orders qualify only if both words carry both tags
                entry["roles"].add(roles[0])
            entry["stems"] = stems
            entry["stem_readings"] = {sid: {r for st in stems for r in stems_of[sid][st]}
                                      for sid in (x.id, y.id)}

    words = defaultdict(list)
    for s in ix.subjects:
        if s.type == "vocabulary" and s.characters:
            words[s.characters].append(s)

    for item in listed:
        roles, problem = _listed_pair(words, item)
        if problem:
            ix.notes.add("listed_transitivity_pair_left_out",
                         [item["transitive"], item["intransitive"], problem])
            continue
        entry = found[_pair(*roles)]
        entry["by"].add("curated")
        entry["roles"].add(roles)

    def match(spelling, kana):
        candidates = [s for s in words.get(spelling, ()) if not kana or kana in _readings(s)]
        return candidates[0].id if len(candidates) == 1 else None

    for t_word, i_word, t_kana, i_kana, page, revid in wiktionary:
        t, i = match(t_word, t_kana), match(i_word, i_kana)
        if t is None or i is None or t == i:
            ix.notes.add("wiktionary_pair_outside_wanikani", [t_word, i_word], limit=10)
            continue
        entry = found[_pair(t, i)]
        entry["by"].add("wiktionary")
        entry["roles"].add((t, i))
        entry["pages"].append({"page": page, "revid": revid})

    for x, y in without_stem:
        if _pair(x.id, y.id) not in found:
            ix.notes.add("transitivity_candidate_without_shared_stem",
                         [x.id, x.characters, y.id, y.characters], limit=200)

    out = []
    for (a, b), entry in sorted(found.items()):
        if len(entry["roles"]) > 1:
            ix.notes.add("transitivity_sources_disagree_on_roles", [a, b])
        transitive, intransitive = (next(iter(entry["roles"])) if len(entry["roles"]) == 1
                                    else (None, None))
        sa, sb = ix.by_id[a], ix.by_id[b]
        (part_a, oku_a), (part_b, oku_b) = (split_okurigana(sa.characters),
                                            split_okurigana(sb.characters))
        readings = entry["stem_readings"]
        sources = {WANIKANI} | ({CURATED} if "curated" in entry["by"] else set()) | (
            {WIKTIONARY} if "wiktionary" in entry["by"] else set())
        out.append(Relation(a, b, "transitivity_pair", {
            "found_by": sorted(entry["by"]),
            "kanji_part": part_a if part_a == part_b else None,
            "stems": entry["stems"],
            "transitive": transitive,
            "intransitive": intransitive,
            "productive_form": _productive_form(sa, sb),
            "wiktionary": sorted(entry["pages"], key=lambda p: (p["page"], p["revid"])),
            "a": _verb_side(sa, oku_a, readings.get(a) or _readings(sa)),
            "b": _verb_side(sb, oku_b, readings.get(b) or _readings(sb)),
        }, sources=tuple(sorted(sources))))
    return out


def visually_similar(ix):
    """WaniKani's own visually_similar_kanji_ids, one relation per pair, with who lists whom."""
    listings = defaultdict(list)
    for s in ix.subjects:
        for position, t in enumerate(s.visually_similar):
            if t == s.id or t not in ix.by_id or any(
                    entry["subject"] == s.id for entry in listings[_pair(s.id, t)]):
                ix.notes.add("visually_similar_dangling_self_or_repeated", [s.id, t])
                continue
            listings[_pair(s.id, t)].append({"subject": s.id, "position": position})
    out = []
    for (a, b), listed_by in listings.items():
        if len(listed_by) == 1:
            lister = listed_by[0]["subject"]
            other = b if lister == a else a
            ix.notes.add("visually_similar_listed_one_way",
                         [lister, ix.by_id[lister].characters, other, ix.by_id[other].characters])
        out.append(Relation(a, b, "visually_similar", {"listed_by": listed_by}))
    return out


def _group_pairs(entries_by_subject, rtype, key_name, extra=None):
    """Pairs of subjects that share a key (a reading, a meaning): each shared key, how many
    subjects have it, and what each side of the pair has under it."""
    members = defaultdict(list)
    for sid in sorted(entries_by_subject):
        for key in entries_by_subject[sid]:
            members[key].append(sid)
    via = defaultdict(list)
    for key in sorted(members):
        group = members[key]
        for x, y in combinations(group, 2):
            via[(x, y)].append({
                key_name: key,
                "group_size": len(group),
                "a": entries_by_subject[x][key],
                "b": entries_by_subject[y][key],
            })
    out = []
    for (a, b), v in via.items():
        evidence = {"via": v}
        if extra:
            evidence.update(extra(a, b))
        out.append(Relation(a, b, rtype, evidence))
    return out


def shared_reading(ix):
    """Homophones, and every other pair of subjects with a reading in common (katakana read as
    hiragana, as the checker compares them). Kana vocabulary has no readings in WaniKani's
    data, so it takes no part."""
    by_subject = {}
    for s in ix.subjects:
        readings = defaultdict(list)
        for r in s.readings:
            readings[normalize_reading(r.text)].append({"type": r.type, "primary": r.primary})
        if readings:
            by_subject[s.id] = {k: _sorted_unique(v) for k, v in readings.items()}
    return _group_pairs(by_subject, "shared_reading", "reading")


# Each kana as (consonant, vowel), for `sounds_alike`. Voiced and half-voiced rows keep their own
# consonant; _BASE maps them back to the unvoiced one. ん, っ and ー have no vowel.
_KANA = {}
for _consonant, _row in {"": "あいうえお", "k": "かきくけこ", "s": "さしすせそ", "t": "たちつてと",
                         "n": "なにぬねの", "h": "はひふへほ", "m": "まみむめも", "y": "や_ゆ_よ",
                         "r": "らりるれろ", "w": "わ___を", "g": "がぎぐげご", "z": "ざじずぜぞ",
                         "d": "だぢづでど", "b": "ばびぶべぼ", "p": "ぱぴぷぺぽ", "small_y": "ゃ_ゅ_ょ",
                         "small": "ぁぃぅぇぉ"}.items():
    for _vowel, _kana in zip("aiueo", _row):
        if _kana != "_":
            _KANA[_kana] = (_consonant, _vowel)
_BASE = {"g": "k", "z": "s", "d": "t", "b": "h", "p": "h"}
_UNVOICE = {"が": "か", "ぎ": "き", "ぐ": "く", "げ": "け", "ご": "こ", "ざ": "さ", "じ": "し",
            "ず": "す", "ぜ": "せ", "ぞ": "そ", "だ": "た", "ぢ": "ち", "づ": "つ", "で": "て",
            "ど": "と", "ば": "は", "び": "ひ", "ぶ": "ふ", "べ": "へ", "ぼ": "ほ", "ぱ": "は",
            "ぴ": "ひ", "ぷ": "ふ", "ぺ": "へ", "ぽ": "ほ"}
_ROW_VOWEL = {kana: vowel for vowel, row in {
    "a": "あかさたなはまやらわゃ", "i": "いきしちにひみり", "u": "うくすつぬふむゆるゅ",
    "e": "えけせてねへめれ", "o": "おこそとのほもよろをょ"}.items() for kana in row}
SOUNDS_ALIKE_MIN_KANA = 3


def sound_skeleton(reading):
    """A reading with voicing, small っ and vowel length taken out: the near misses the sink's
    kana diff calls near (が→か; っ dropped; a vowel kana that only lengthens the kana before it,
    and ー). Two readings with the same skeleton are not `sounds_alike`: round 6 tested them
    separately, and they had no weight."""
    out, previous = [], None
    for ch in reading:
        ch = _UNVOICE.get(ch, ch)
        if ch == "っ":
            continue
        vowel = {"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お"}.get(_ROW_VOWEL.get(previous))
        if previous and (ch == "ー" or (ch in "あいうえお" and (
                ch == vowel or (ch == "う" and vowel == "お") or (ch == "い" and vowel == "え")))):
            continue
        out.append(ch)
        previous = ch
    return "".join(out)


def kana_change(x, y):
    """How reading y differs from reading x, if by exactly one kana that passes the gate:
    ("vowel" | "consonant" | "extra_kana", position), else None. A changed kana must keep its
    consonant (voicing aside: the vowel changed) or its vowel (the consonant changed); ん, っ
    and ー have no vowel, so a change to or from them does not pass. One kana added or dropped
    anywhere passes; its position is in the longer reading."""
    if len(x) == len(y):
        at = [k for k in range(len(x)) if x[k] != y[k]]
        if len(at) != 1 or x[at[0]] not in _KANA or y[at[0]] not in _KANA:
            return None
        (cx, vx), (cy, vy) = _KANA[x[at[0]]], _KANA[y[at[0]]]
        if _BASE.get(cx, cx) == _BASE.get(cy, cy):
            return "vowel", at[0]
        if vx == vy:
            return "consonant", at[0]
        return None
    longer, shorter = (x, y) if len(x) > len(y) else (y, x)
    if len(longer) != len(shorter) + 1:
        return None
    for k in range(len(longer)):
        if longer[:k] + longer[k + 1:] == shorter:
            return "extra_kana", k
    return None


def sounds_alike(ix):
    """Two words whose readings, each of SOUNDS_ALIKE_MIN_KANA kana or more, differ by one kana
    that keeps its consonant or its vowel, or by one kana added or dropped (求める もとめる and
    認める みとめる; 要因 よういん and 用意 ようい). Not when the words share a reading
    (`shared_reading` holds that), nor when any two of their readings differ only in length,
    voicing or small っ (`sound_skeleton`).

    terrain-fit's round 6 (D31) found the one-kana link between known words on both word axes,
    and that on readings it catches wrong answers no other relation does. The gate on a changed
    kana is the cut that followed: it halves the pairs and keeps most of what the test found.
    `a_count` and `b_count` say how many words each side sounds alike to: the hub count, as
    `group_size` is elsewhere, for a consumer to down-weight a short reading with many."""
    readings = {}
    for s in ix.subjects:
        if s.type == "vocabulary":
            texts = {normalize_reading(r.text) for r in s.readings}
            if texts:
                readings[s.id] = texts
    skeletons = {sid: {sound_skeleton(r) for r in texts} for sid, texts in readings.items()}
    by_gap = defaultdict(set)  # a reading with one kana left out, or blanked at a place -> words
    whole = defaultdict(set)
    for sid in sorted(readings):
        for r in readings[sid]:
            if len(r) < SOUNDS_ALIKE_MIN_KANA:
                continue
            whole[r].add(sid)
            for k in range(len(r)):
                by_gap[(r[:k], r[k + 1:], k)].add(sid)
                by_gap[(r[:k] + r[k + 1:],)].add(sid)
    candidates = set()
    for key, members in by_gap.items():
        if len(key) == 3:
            candidates |= {_pair(x, y) for x, y in combinations(sorted(members), 2)}
        else:
            candidates |= {_pair(x, y) for x in members for y in whole.get(key[0], ()) if x != y}
    found = {}
    for a, b in sorted(candidates):
        if readings[a] & readings[b] or skeletons[a] & skeletons[b]:
            continue
        via = []
        for ra in sorted(readings[a]):
            for rb in sorted(readings[b]):
                if min(len(ra), len(rb)) < SOUNDS_ALIKE_MIN_KANA:
                    continue
                change = kana_change(ra, rb)
                if change:
                    via.append({"a": ra, "b": rb, "change": change[0], "position": change[1]})
        if via:
            found[(a, b)] = via
    count = defaultdict(int)
    for a, b in found:
        count[a] += 1
        count[b] += 1
    return [Relation(a, b, "sounds_alike", {"via": via, "a_count": count[a], "b_count": count[b]})
            for (a, b), via in found.items()]


def _accepted_meanings(subject):
    """normalized meaning -> the subject's accepted meanings under it (text and type)."""
    out = defaultdict(list)
    for m in subject.meanings:
        if m.accepted:
            out[normalize_meaning(m.text)].append({"text": m.text, "type": m.type})
    return {k: _sorted_unique(v) for k, v in out.items()}


def coverage_flags(check, a, b, exact):
    """The coverage flags of a pair: `exact`, each side's accepted meanings, compared as sets
    (a_accepts_all_of_b: every accepted meaning of b is one of a's), and beside them the same
    question put to the device's check, typo tolerance and blacklist included (T4a.1)."""
    return {
        "a_accepts_all_of_b": exact[b] <= exact[a],
        "b_accepts_all_of_a": exact[a] <= exact[b],
        "a_accepts_all_of_b_within_tolerance": check.accepts_all(a, b),
        "b_accepts_all_of_a_within_tolerance": check.accepts_all(b, a),
    }


def shared_meaning(ix):
    """Pairs that accept the same English answer, after the checker's normalization. On the
    meaning axis that answer cannot tell the pair apart. The coverage flags say it for the
    whole list: when a_accepts_all_of_b holds, every accepted meaning of b is one of a's, so a
    confusion of a with b is invisible there. The exact flags compare the lists; the
    `_within_tolerance` ones ask the device's check, which also takes a near miss."""
    accepted = {s.id: _accepted_meanings(s) for s in ix.subjects}
    accepted = {sid: m for sid, m in accepted.items() if m}
    exact = {sid: set(m) for sid, m in accepted.items()}

    def coverage(a, b):
        return coverage_flags(ix.meaning_check, a, b, exact)

    return _group_pairs(accepted, "shared_meaning", "meaning", coverage)


def twins(ix):
    """Subjects of different types written with the same characters: radical 口, kanji 口 and
    word 口. WaniKani teaches each as its own item. In the first analysis twins were the largest
    single effect on the meaning axis, and protective on average, so a consumer must be able to
    tell them apart from the relations along which items compete (BRIEF.md T3a). The meanings
    they share, and `shared_meaning`'s coverage flags, say whether a mix-up between them could
    be seen on the meaning axis at all."""
    by_characters = defaultdict(list)
    for s in ix.subjects:
        if s.characters:
            by_characters[s.characters].append(s)
    accepted = {s.id: set(_accepted_meanings(s)) for s in ix.subjects}
    out = []
    for characters in sorted(by_characters):
        for x, y in combinations(by_characters[characters], 2):
            if x.type == y.type:
                ix.notes.add("same_characters_same_type", [x.id, y.id])
                continue
            a, b = _pair(x.id, y.id)
            out.append(Relation(a, b, "twin", {
                "shared_meanings": sorted(accepted[a] & accepted[b]),
                **coverage_flags(ix.meaning_check, a, b, accepted),
            }))
    return out


def anticipated_confusion(ix, earlier):
    """A→B when one of A's BLACKLIST meanings is an accepted meaning of B: WaniKani marks B's
    answer wrong on A on purpose. Directed, and on the meaning axis.

    Its dimension is answer_list: the relation lives in WaniKani's English lists, which do not
    say why. Whatever else relates the pair is listed in `also`. Two facts per entry help a
    consumer read it: `group_size`, how many subjects accept the blacklisted meaning, and
    `within_typo_tolerance_of`, A's own meanings that the checker would otherwise have accepted
    the blacklisted text as a typo of (亅 "Barb" against "Bark"). Many entries exist for that
    reason alone, whatever else happens to accept the word.
    """
    others = defaultdict(set)
    for r in earlier:
        others[_pair(r.a, r.b)].add(r.type)
    accepted = {s.id: _accepted_meanings(s) for s in ix.subjects}
    owners = defaultdict(list)
    for sid in sorted(accepted):
        for meaning in accepted[sid]:
            owners[meaning].append(sid)

    entries = defaultdict(list)
    for s in ix.subjects:
        own = [(m.text, normalize_meaning(m.text)) for m in s.meanings if m.accepted]
        for m in s.meanings:
            if m.accepted:
                continue
            blacklisted = normalize_meaning(m.text)
            if s.id in owners.get(blacklisted, ()):
                ix.notes.add("blacklist_also_accepted_by_same_subject", [s.id, m.text])
            targets = [t for t in owners.get(blacklisted, ()) if t != s.id]
            if not targets:
                ix.notes.add("blacklist_accepted_by_no_other_subject", [s.id, m.text])
                continue
            near = sorted({text for text, norm in own
                           if within_typo_tolerance(blacklisted, norm)})
            for t in targets:
                entries[(s.id, t)].append({
                    "blacklisted": m.text,
                    "accepted_as": accepted[t][blacklisted],
                    "group_size": len(owners[blacklisted]),
                    "within_typo_tolerance_of": near,
                })
    out = []
    for (a, b), found in entries.items():
        out.append(Relation(a, b, "anticipated_confusion", {
            "entries": sorted(_sorted_unique(found), key=lambda e: e["blacklisted"]),
            "reciprocal": (b, a) in entries,
            "also": sorted(others.get(_pair(a, b), ())),
        }))
    return out


def derive(subjects, listed_transitivity=(), wiktionary_pairs=(), notes=None, extra=()):
    """Every relation, in a fixed order, and the build's notes. `listed_transitivity` is the
    pairs of curated/transitivity.json; `wiktionary_pairs` is wiktionary.verb_pairs(). `extra`
    is the relations of later phases (wider.derive), included before `anticipated_confusion`
    so that its `also` names every other type between a pair."""
    notes = notes if notes is not None else Notes()
    ix = Index(subjects, notes)
    for s in ix.subjects:
        if s.type == "kana_vocabulary" and s.components:
            notes.add("kana_vocabulary_with_components", s.id)
        for m in s.meanings:
            if m.type.startswith("unknown"):
                notes.add("meaning_of_unknown_type", [s.id, m.type])
        for p in s.parts_of_speech:
            if p.startswith("unknown"):
                notes.add("part_of_speech_unknown", [s.id, p])
            elif p not in FORK_PARTS_OF_SPEECH:  # T5.1: kept, though the device drops it
                notes.add("part_of_speech_the_fork_does_not_know", [s.id, p])
    relations = []
    for derive_type in (has_component, shared_component, shared_kanji, visually_similar,
                        shared_reading, sounds_alike, shared_meaning, twins):
        relations += derive_type(ix)
    relations += transitivity_pairs(ix, listed_transitivity, wiktionary_pairs)
    relations += list(extra)
    relations += anticipated_confusion(ix, relations)
    relations.sort(key=lambda r: r.key)
    check(relations, ix.by_id)
    return relations, notes


def check(relations, by_id):
    """The invariants the file's schema also enforces, checked before anything is written."""
    seen = set()
    for r in relations:
        if r.type not in TYPES:
            raise ValueError(f"unknown relation type {r.type}")
        if r.a == r.b or r.a not in by_id or r.b not in by_id:
            raise ValueError(f"bad endpoints {r.key}")
        if not r.directed and not r.a < r.b:
            raise ValueError(f"symmetric relation not stored a < b: {r.key}")
        if r.key in seen:
            raise ValueError(f"duplicate relation {r.key}")
        seen.add(r.key)
