"""T3: relations from sources beyond WaniKani's own data, and the kanji facts table.

Every relation still runs between two WaniKani subjects (FORMAT.md: `relation.a` and `b` are
subject ids, always). A source's kanji and words are matched to subjects by their characters,
and a word also by its reading; what names something WaniKani does not teach is counted in
the manifest's notes and left out.

A type is a mechanism, and its sources are who says so. Where several sources can say the
same thing (`same_word`, `antonym`, `near_synonym`, `shape_neighbour`), the evidence says which
did (`found_by`) and keeps each one's details under its key, and `sources` names them. Nothing
is combined: a source that publishes a measurement (the visual measures) has it kept as it
gives it, beside its rank.

- lexical: `same_word` (a dictionary's one word, two WaniKani spellings), `alternative_kanji`
  (the kanji those spellings swap), `see_also` (JMdict's cross-reference)
- word_family: `part_of_speech_pair` (放送 and 放送する)
- semantic: `antonym` (Kanjium, JMdict, WordNet), `near_synonym` (Kanjium, WordNet)
- visual: `shape_neighbour` (Kanjium's and White Rabbit's lists of look-alikes, and the
  nearest by Yencken's two measures and kanjidist's transport distance)
- phonological: `phonetic_series` (Kanjium's phonetic components)
"""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from . import wordnet
from .alignment import SOKUON_BEFORE
from .relations import WANIKANI, Relation, _pair
from .text import normalize_reading

JMDICT, JMDICT_FURIGANA, WORDNET, KANJIDIC2 = "jmdict", "jmdict_furigana", "wordnet", "kanjidic2"
KANJIUM_LOOKALIKES, KANJIUM_SYNONYMS = "kanjium_lookalikes", "kanjium_synonyms"
KANJIUM_ANTONYMS, KANJIUM_KANJIDICT = "kanjium_antonyms", "kanjium_kanjidict"
KANJIUM_PHONETICS = "kanjium_phonetics"
YENCKEN_STROKE_EDIT, YENCKEN_YEH_LI = "yencken_stroke_edit", "yencken_yeh_li"
YENCKEN_FLASHCARDS, KANJIDIST_TRANSPORT = "yencken_flashcards", "kanjidist_transport"

# What kanji_info keeps of KANJIDIC2 (its English meanings are T4a's, dictionary.py).
KANJI_FACTS = ("grade", "strokes", "frequency", "jlpt", "radical")
# The endings that make one WaniKani word another part of speech of the same word.
ENDINGS = ("する", "に", "の", "な", "と")
# A word matched to a JMdict entry through these lookups is that entry's word. `outer_kana_apart`
# matched only the word's kanji part (放送する through 放送), so it is left out here.
WORD_LOOKUPS = {"exact", "kana_insensitive", "without_affix_marker", None}


@dataclass(frozen=True)
class Sources:
    """The T3 datasets, parsed (build.load_inputs; tests use excerpts)."""
    jmdict: object  # jmdict.Lexicon
    wordnet: object  # wordnet.WordNet
    kanjidic2: dict  # kanji_sources.kanjidic2()
    kanjium_lookalikes: dict  # kanji_sources.kanjium_groups()
    kanjium_synonyms: dict
    kanjium_antonyms: dict
    kanjium_phonetic_of: dict  # kanji_sources.kanjium_phonetic_of(), from kanjium_kanjidict
    kanjium_phonetics: dict  # kanji_sources.kanjium_phonetics()
    yencken_stroke_edit: dict  # kanji_sources.nearest()
    yencken_yeh_li: dict
    yencken_flashcards: list  # kanji_sources.flashcards()
    kanjidist_transport: dict  # kanji_sources.kanjidist()


class Found:
    """Evidence gathered per pair and per source, before it becomes relations."""

    def __init__(self):
        self.by_pair = defaultdict(dict)  # (a, b) -> {source key: evidence}

    def get(self, pair, source, make):
        return self.by_pair[pair].setdefault(source, make())

    def relations(self, rtype, finish=lambda source, evidence: evidence):
        out = []
        for (a, b), per_source in self.by_pair.items():
            evidence = {k: finish(k, v) for k, v in sorted(per_source.items())}
            evidence["found_by"] = sorted(per_source)
            out.append(Relation(a, b, rtype, evidence, _sources(per_source)))
        return out


def _sources(keys):
    """A relation's `sources`, sorted as T1's are: always wanikani, whose subjects every relation
    joins, and the rest."""
    return tuple(sorted(set(keys) | {WANIKANI}))


# ── lexical: what JMdict says about WaniKani's words ──────────────────────────────────────


def _word_entries(words):
    """{(subject, reading in hiragana): JMdict entry ids}, for the readings matched to an entry
    as a whole word (T2's lookups, and JMdict's tags for the unaligned)."""
    out = {}
    for w in words:
        if w["method"] in WORD_LOOKUPS and w["jmdict"]:
            out[(w["subject"], normalize_reading(w["reading"]))] = set(w["jmdict"])
    return out


def _swaps(a_segs, b_segs):
    """Where two aligned spellings of one reading differ, segment by segment, or None when their
    segments do not correspond (a different split, or a group of kanji on one side)."""
    if not a_segs or not b_segs or [s["kana"] for s in a_segs] != [s["kana"] for s in b_segs]:
        return None
    out = []
    for x, y in zip(a_segs, b_segs):
        if x["characters"] != y["characters"]:
            out.append({"kana": x["kana"],
                        "a": {"characters": x["characters"], "kanji": x["kanji"]},
                        "b": {"characters": y["characters"], "kanji": y["kanji"]}})
    return out


def same_words(words, segments, subjects, wn, wn_matches, notes):
    """`same_word`: two WaniKani words that a dictionary files as one word spelled two ways,
    read the same (上る, 登る and 昇る, all のぼる). JMdict says so by matching both to one entry
    through one reading; WordNet by matching both to one entry whose readings include one they
    share. wnja merges homographs, so its entry alone is not enough: 下 (した) and 元 (もと) share
    one and are not one word.

    And `alternative_kanji`: the kanji those spellings swap at the same kana (上, 登 and 昇 at
    のぼ), from the reading alignment."""
    readings = {s.id: {normalize_reading(r.text) for r in s.readings} for s in subjects}
    found = defaultdict(lambda: defaultdict(lambda: {"entries": set(), "readings": set()}))
    readers = defaultdict(set)  # (JMdict entry, reading) -> subjects
    for (subject, reading), entries in _word_entries(words).items():
        for e in entries:
            readers[(e, reading)].add(subject)
    for (entry, reading), ids in readers.items():
        for a, b in combinations(sorted(ids), 2):
            found[(a, b)][JMDICT]["entries"].add(entry)
            found[(a, b)][JMDICT]["readings"].add(reading)
    wn_readers = defaultdict(set)  # wnja entry -> subjects
    for sid, entries in wn_matches.items():
        for e in entries:
            wn_readers[e].add(sid)
    for entry, ids in sorted(wn_readers.items()):
        for a, b in combinations(sorted(ids), 2):
            common = readings[a] & readings[b] & wn.entries[entry].readings
            if common:
                found[(a, b)][WORDNET]["entries"].add(entry)
                found[(a, b)][WORDNET]["readings"] |= common
    segs = defaultdict(list)
    for s in segments:
        segs[(s["subject"], normalize_reading(s["reading"]))].append(s)
    same, via = [], defaultdict(list)
    for (a, b), per_source in sorted(found.items()):
        found_by = sorted(per_source)
        swaps = {}
        for reading in sorted(set().union(*(f["readings"] for f in per_source.values()))):
            swaps[reading] = _swaps(sorted(segs.get((a, reading), []), key=lambda s: s["position"]),
                                    sorted(segs.get((b, reading), []), key=lambda s: s["position"]))
        evidence = {"found_by": found_by,
                    "readings": [{"reading": r, "swaps": swaps[r]} for r in sorted(swaps)]}
        for source in found_by:
            evidence[source] = {"entries": sorted(per_source[source]["entries"])}
        compared = any(v is not None for v in swaps.values())
        same.append(Relation(a, b, "same_word", evidence, _sources(
            found_by + ([JMDICT_FURIGANA] if compared else []))))
        for reading, found_swaps in swaps.items():
            if found_swaps is None:
                notes.add("same_word_spellings_not_comparable", [a, b, reading])
                continue
            for sw in found_swaps:
                x, y = sw["a"]["kanji"], sw["b"]["kanji"]
                if x is None or y is None or x == y:
                    continue
                words_ = (a, b) if x < y else (b, a)
                via[_pair(x, y)].append({"a": words_[0], "b": words_[1], "reading": reading,
                                         "kana": sw["kana"], "found_by": found_by})
    alternative = []
    for (x, y), v in sorted(via.items()):
        found_by = sorted({f for e in v for f in e["found_by"]})
        alternative.append(Relation(x, y, "alternative_kanji", {"via": sorted(
            v, key=lambda e: (e["a"], e["b"], e["reading"]))},
            _sources(found_by + [JMDICT_FURIGANA])))
    return same, alternative


def cross_references(words, subjects, lexicon, notes):
    """JMdict's cross-references between WaniKani words, by kind (`antonym`, and `related`,
    JMdict's "see also"): {kind: {(a, b): [citation]}}. A citation says which word's entry
    cites which word's, in which sense."""
    by_id = {s.id: s for s in subjects}
    entry_words, word_entries = defaultdict(set), defaultdict(set)
    for (subject, _), entries in _word_entries(words).items():
        for e in entries:
            entry_words[e].add(subject)
            word_entries[subject].add(e)
    found = {"antonym": defaultdict(list), "related": defaultdict(list)}
    for x in sorted(word_entries):
        for e in sorted(word_entries[x]):
            for kind, sense, xref, spellings in lexicon.entries[e].xrefs:
                if spellings != ("*",) and by_id[x].characters not in spellings:
                    continue  # the sense belongs to another spelling of the entry
                ids, named, target_sense = lexicon.candidates(xref)
                if len(ids) != 1:
                    kind_of_miss = "names_no_entry" if not ids else "fits_several_entries"
                    notes.add(f"jmdict_cross_reference_{kind_of_miss}", [e, list(xref)])
                    continue
                target = next(iter(ids))
                targets = entry_words.get(target, set())
                if named:
                    spelled = {t for t in targets if by_id[t].characters == named}
                    targets = spelled or targets
                if not targets:
                    notes.add("jmdict_cross_reference_outside_wanikani", limit=0)
                for t in sorted(targets - {x}):
                    found[kind][_pair(x, t)].append({
                        "from": x, "to": t, "entry": e, "sense": sense, "to_entry": target,
                        "to_sense": target_sense})
    return {kind: {pair: sorted(cites, key=lambda c: (c["from"], c["entry"], c["sense"],
                                                      c["to_entry"]))
                   for pair, cites in pairs.items()} for kind, pairs in found.items()}


def part_of_speech_pairs(subjects):
    """a → b when b is a with an ending that makes it another part of speech of the same word:
    放送 and 放送する, 急 and 急に. b's reading must be one of a's readings with the ending, which
    keeps out 行 and 行く, and 主 (ぬし) and 主に (おもに). Before する, a last つ, く or ち may
    become a small っ, as T2 labels it: 罰 ばつ, 罰する ばっする (`changes`)."""
    words = defaultdict(list)
    for s in subjects:
        if s.type == "vocabulary" and s.characters:
            words[s.characters].append(s)
    out = []
    for b in (s for group in words.values() for s in group):
        b_readings = {normalize_reading(r.text) for r in b.readings}
        for ending in ENDINGS:
            base = b.characters[:-len(ending)]
            if not b.characters.endswith(ending) or not base:
                continue
            for a in words.get(base, ()):
                a_readings = {normalize_reading(r.text) for r in a.readings}
                if any(r + ending in b_readings for r in a_readings):
                    changes = []
                elif ending == "する" and any(r[-1:] in SOKUON_BEFORE and r[:-1] + "っする"
                                              in b_readings for r in a_readings):
                    changes = ["sokuon"]
                else:
                    continue
                out.append(Relation(a.id, b.id, "part_of_speech_pair", {
                    "ending": ending, "changes": changes,
                    "a_parts_of_speech": list(a.parts_of_speech),
                    "b_parts_of_speech": list(b.parts_of_speech)}))
    return sorted(out, key=lambda r: r.key)


# ── WordNet ──────────────────────────────────────────────────────────────────────────────


def wordnet_matches(subjects, wn, notes):
    """{subject: wnja entry ids} for every WaniKani word WordNet has (wordnet.match)."""
    out = {}
    for s in sorted(subjects, key=lambda s: s.id):
        if s.type != "vocabulary":
            continue
        how, entries = wordnet.match(wn, s)
        if how is None:
            notes.add("wordnet_word_not_found", [s.id, s.characters], limit=20)
        else:
            notes.add(f"wordnet_matched_by_{how}", limit=0)
            out[s.id] = set(entries)
    return out


def wordnet_evidence(wn, entries_of, same_lexeme, notes):
    """(near_synonym, antonym): {(a, b): evidence} from Japanese WordNet. A pair shares a synset,
    or has synsets WordNet opposes. `group_size` counts the WaniKani words in the synset, and
    each side's `senses` counts its synsets: the more senses a word has, the less likely the
    shared one is the sense WaniKani teaches. Two words matched to one entry share every
    synset, so they are left to `same_word` (or to nothing, for a homograph wnja merged)."""
    synsets_of = {sid: sorted({sy for e in entries for sy in wn.entries[e].synsets})
                  for sid, entries in entries_of.items()}
    members = defaultdict(list)
    for sid in sorted(synsets_of):
        for sy in synsets_of[sid]:
            members[sy].append(sid)

    def distinct_words(x, y):
        return not entries_of[x] & entries_of[y]

    shared = defaultdict(list)
    for sy in sorted(members):
        for a, b in combinations(members[sy], 2):
            shared[(a, b)].append(sy)
    near = {}
    for (a, b), synsets in sorted(shared.items()):
        if not distinct_words(a, b):
            notes.add("wordnet_pair_is_one_entry", limit=0)
        elif (a, b) in same_lexeme:
            notes.add("wordnet_pair_is_one_lexeme", [a, b], limit=10)
        else:
            near[(a, b)] = [{"synset": sy, "ili": wn.ili.get(sy, ""),
                             "group_size": len(members[sy])} for sy in synsets]
    opposed = defaultdict(set)
    for sy in sorted(members):
        for other in wn.antonyms.get(sy, ()):
            for x in members[sy]:
                for y in members.get(other, ()):
                    if x != y and distinct_words(x, y):
                        a, b = _pair(x, y)
                        opposed[(a, b)].add((sy, other) if x == a else (other, sy))

    def senses(a, b):
        return {"a_senses": len(synsets_of[a]), "b_senses": len(synsets_of[b])}

    return ({pair: dict(senses(*pair), shared=shared) for pair, shared in near.items()},
            {pair: dict(senses(*pair), opposed=[{"a": x, "b": y} for x, y in sorted(pairs)])
             for pair, pairs in opposed.items()})


# ── kanji-level lists and measures ───────────────────────────────────────────────────────


def _listed(found, source, groups, kanji_ids, notes):
    """A curated list of kanji pairs: who lists whom (`listed_by`, subject ids)."""
    for kanji, listed in sorted(groups.items()):
        for other in listed:
            if kanji not in kanji_ids or other not in kanji_ids:
                notes.add(f"{source}_outside_wanikani", [kanji, other], limit=10)
                continue
            pair = _pair(kanji_ids[kanji], kanji_ids[other])
            found.get(pair, source, lambda: {"listed_by": set()})["listed_by"].add(
                kanji_ids[kanji])


def _flashcards(found, cards, kanji_ids, notes):
    for number, kanji, similar in cards:
        for other in similar:
            if other == kanji:  # card 250 prints 試 among its own look-alikes
                notes.add(f"{YENCKEN_FLASHCARDS}_lists_the_kanji_itself", [number, kanji])
                continue
            if kanji not in kanji_ids or other not in kanji_ids:
                notes.add(f"{YENCKEN_FLASHCARDS}_outside_wanikani", [kanji, other], limit=10)
                continue
            ev = found.get(_pair(kanji_ids[kanji], kanji_ids[other]), YENCKEN_FLASHCARDS,
                           lambda: {"cards": set(), "listed_by": set()})
            ev["cards"].add(number)
            ev["listed_by"].add(kanji_ids[kanji])


def _measured(found, source, lists, kanji_ids, name, higher_is_nearer, notes):
    """A published nearest-neighbour list: the measurement as the source gives it (`name` is
    `similarity` or `distance`), and each side's rank for the other. Ranks count from 1, and
    equal measurements share a rank."""
    for pivot, neighbours in sorted(lists.items()):
        values = [v for _, v in neighbours]
        for other, value in neighbours:
            nearer = sum(1 for v in values if (v > value if higher_is_nearer else v < value))
            if other == pivot:
                notes.add(f"{source}_lists_the_kanji_itself", pivot)
                continue
            if pivot not in kanji_ids or other not in kanji_ids:
                notes.add(f"{source}_outside_wanikani", limit=0)
                continue
            x, y = kanji_ids[pivot], kanji_ids[other]
            ev = found.get(_pair(x, y), source, lambda: {name: value, "a_ranks_b": None,
                                                         "b_ranks_a": None})
            if ev[name] != value:
                notes.add(f"{source}_measurement_differs_by_direction", [pivot, other])
            ev["a_ranks_b" if x < y else "b_ranks_a"] = nearer + 1


def _finish(source, evidence):
    """Sets become sorted lists, so that the evidence is JSON and does not depend on order."""
    return {k: sorted(v) if isinstance(v, set) else v for k, v in evidence.items()}


def phonetic_series(kanji, phonetic_of, phonetics, notes):
    """`phonetic_series`: two kanji with the same phonetic component, per Kanjium (清, 晴, 精 and
    静 all have 青). `shared_onyomi` is what the two share of WaniKani's on'yomi."""
    series = defaultdict(list)
    for s in kanji:
        if s.characters in phonetic_of:
            series[phonetic_of[s.characters]].append(s)
    out = []
    for phonetic, members in sorted(series.items()):
        info = phonetics.get(phonetic)
        if info is None:
            notes.add("phonetic_without_readings", phonetic)
        for x, y in combinations(sorted(members, key=lambda s: s.id), 2):
            onyomi = [{normalize_reading(r.text) for r in s.readings if r.type == "onyomi"}
                      for s in (x, y)]
            out.append(Relation(x.id, y.id, "phonetic_series", {
                "phonetic": phonetic,
                "phonetic_readings": info["readings"] if info else [],
                "phonetic_kind": info["kind"] if info else None,
                "group_size": len(members),
                "shared_onyomi": sorted(onyomi[0] & onyomi[1]),
            }, _sources([KANJIUM_KANJIDICT, KANJIUM_PHONETICS])))
    return out


def kanji_info(kanji, kanjidic2, phonetic_of, notes):
    """One row per WaniKani kanji: KANJIDIC2's grade, stroke count, frequency rank, JLPT level
    and classical radical, and Kanjium's phonetic component."""
    rows = []
    for s in sorted(kanji, key=lambda s: s.id):
        facts = kanjidic2.get(s.characters)
        if facts is None:
            notes.add("kanji_not_in_kanjidic2", [s.id, s.characters])
        phonetic = phonetic_of.get(s.characters)
        rows.append({"subject": s.id, **{k: (facts or {}).get(k) for k in KANJI_FACTS},
            "phonetic": phonetic,
            "sources": ([KANJIDIC2] if facts else []) + ([KANJIUM_KANJIDICT] if phonetic else [])})
    return rows


def derive(subjects, words, segments, src, notes):
    """Every T3 relation, and the kanji_info rows."""
    kanji = [s for s in subjects if s.type == "kanji" and s.characters]
    kanji_ids = {s.characters: s.id for s in kanji}
    wn_matches = wordnet_matches(subjects, src.wordnet, notes)
    same, alternative = same_words(words, segments, subjects, src.wordnet, wn_matches, notes)
    pos_pairs = part_of_speech_pairs(subjects)
    same_lexeme = {(r.a, r.b) for r in same} | {_pair(r.a, r.b) for r in pos_pairs}
    xrefs = cross_references(words, subjects, src.jmdict, notes)
    wn_near, wn_opposed = wordnet_evidence(src.wordnet, wn_matches, same_lexeme, notes)

    antonym, near, looks = Found(), Found(), Found()
    for pair, cites in xrefs["antonym"].items():
        antonym.by_pair[pair][JMDICT] = {"citations": cites}
    for pair, ev in wn_opposed.items():
        antonym.by_pair[pair][WORDNET] = ev
    for pair, ev in wn_near.items():
        near.by_pair[pair][WORDNET] = ev
    _listed(antonym, KANJIUM_ANTONYMS, src.kanjium_antonyms, kanji_ids, notes)
    _listed(near, KANJIUM_SYNONYMS, src.kanjium_synonyms, kanji_ids, notes)
    _listed(looks, KANJIUM_LOOKALIKES, src.kanjium_lookalikes, kanji_ids, notes)
    _flashcards(looks, src.yencken_flashcards, kanji_ids, notes)
    _measured(looks, YENCKEN_STROKE_EDIT, src.yencken_stroke_edit, kanji_ids, "similarity",
              True, notes)
    _measured(looks, YENCKEN_YEH_LI, src.yencken_yeh_li, kanji_ids, "similarity", True, notes)
    _measured(looks, KANJIDIST_TRANSPORT, src.kanjidist_transport, kanji_ids, "distance",
              False, notes)

    relations = same + alternative + pos_pairs
    relations += [Relation(a, b, "see_also", {"citations": cites}, _sources([JMDICT]))
                  for (a, b), cites in sorted(xrefs["related"].items())]
    relations += antonym.relations("antonym", _finish)
    relations += near.relations("near_synonym", _finish)
    relations += looks.relations("shape_neighbour", _finish)
    relations += phonetic_series(kanji, src.kanjium_phonetic_of, src.kanjium_phonetics, notes)
    rows = kanji_info(kanji, src.kanjidic2, src.kanjium_phonetic_of, notes)
    return sorted(relations, key=lambda r: r.key), rows
