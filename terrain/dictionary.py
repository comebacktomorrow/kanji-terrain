"""T4a, its structured half: each subject's English as the dictionaries give it.

WaniKani's answer lists (T3a) are the English the checker takes. A dictionary's English is a
second list: what the kanji or word means by KANJIDIC2 or JMdict, whether WaniKani takes it or
not. A typed meaning on the dictionary's list and not on WaniKani's is the right concept in
English WaniKani does not accept (TAXONOMY.md M7). One on neither list is a near miss or a gap
(M9, M10), which the meaning vectors measure. This file lists; the sink compares.

- A kanji's rows are KANJIDIC2's English meanings, in its order (`lookup` is `character`).
- A word's rows are the glosses of the JMdict entries T2 matched its readings to, sense by
  sense (`word`). A word T2 matched through its kanji alone, 放送する through 放送, gets that
  entry's glosses as `core`: the same word, another part of speech. A sense JMdict restricts to
  other spellings or readings is left out: 上る, 登る and 昇る share one entry, and its fourth
  sense is 昇る's alone.
- A word WaniKani writes in kana alone is looked up by its kana (`kana`): the one entry that
  has that reading, or of several, the ones whose reading JMdict marks common, then of those
  the ones JMdict marks as usually written in kana (`uk`), then the ones written in kana alone.
  So する is 為る's, この is 此の's, and あの is 彼の's "that", not the interjection JMdict spells
  あの alone. Only its unrestricted senses are taken. A word that still fits several entries is
  noted, not guessed.
- Radicals have none: their names are WaniKani's.
"""

from collections import defaultdict

from .store import canonical_json
from .text import katakana_to_hiragana, normalize_meaning

KANJIDIC2, JMDICT = "kanjidic2", "jmdict"
# T2's lookups (alignment.METHODS) by what they matched: the whole word, or its kanji core.
WHOLE_WORD = {"exact", "kana_insensitive", "without_affix_marker", None}
CORE = {"outer_kana_apart"}


def _applies(sense, spellings, readings):
    """Does a JMdict sense belong to one of these spellings and readings (in hiragana)?"""
    kanji_ok = sense.applies_to_kanji == ("*",) or bool(set(sense.applies_to_kanji) & spellings)
    kana = {katakana_to_hiragana(k) for k in sense.applies_to_kana}
    kana_ok = sense.applies_to_kana == ("*",) or bool(kana & readings)
    return kanji_ok and kana_ok


def _tags(sense):
    tags = {"pos": list(sense.part_of_speech), "misc": list(sense.misc),
            "field": list(sense.field), "dialect": list(sense.dialect)}
    return canonical_json({k: v for k, v in tags.items() if v}) if any(tags.values()) else None


def _kana_index(lexicon):
    index = defaultdict(set)
    for text, ids in lexicon.by_kana.items():
        index[katakana_to_hiragana(text)] |= ids
    return index


def _kana_entry(lexicon, kana_index, characters, notes, sid):
    ids = lexicon.by_kana.get(characters) or kana_index.get(katakana_to_hiragana(characters), set())
    folded = katakana_to_hiragana(characters)
    for prefer in (lambda e: folded in {katakana_to_hiragana(k) for k in e.common_kana},
                   lambda e: any("uk" in sense.misc for sense in e.senses),
                   lambda e: not e.kanji):  # written in kana alone
        if len(ids) > 1:
            ids = {i for i in ids if prefer(lexicon.entries[i])} or ids
    if len(ids) == 1:
        return next(iter(ids))
    notes.add("kana_word_fits_several_entries" if ids else "kana_word_not_in_jmdict",
              [sid, characters, sorted(ids)[:5]])
    return None


def rows(subjects, words, lexicon, kanjidic2, notes):
    """The dictionary_meaning rows, in key order."""
    matched = defaultdict(lambda: defaultdict(lambda: {"spellings": set(), "readings": set()}))
    how = {}  # (subject, entry) -> "word" or "core"
    for w in words:
        if not w["jmdict"] or not w.get("lookup"):
            continue
        if w["method"] in WHOLE_WORD:
            kind = "word"
        elif w["method"] in CORE:
            kind = "core"
        else:
            continue
        spelling, reading = w["lookup"]
        for entry in w["jmdict"]:
            m = matched[w["subject"]][entry]
            m["spellings"].add(spelling)
            m["readings"].add(reading)
            # A word matched both ways to one entry is that entry's word.
            if how.get((w["subject"], entry)) != "word":
                how[(w["subject"], entry)] = kind
    kana_index = _kana_index(lexicon)
    out = []
    for s in sorted(subjects, key=lambda s: s.id):
        found = []
        if s.type == "kanji":
            facts = kanjidic2.get(s.characters)
            meanings = (facts or {}).get("meanings") or []
            if not meanings:
                notes.add("kanji_without_kanjidic2_english", [s.id, s.characters])
            found = [(KANJIDIC2, None, None, "character", text, None, None) for text in meanings]
        elif s.type == "vocabulary":
            for entry in sorted(matched.get(s.id, {}), key=int):
                m = matched[s.id][entry]
                for sense in lexicon.entries[entry].senses:
                    if _applies(sense, m["spellings"], m["readings"]):
                        found += [(JMDICT, entry, sense.number, how[(s.id, entry)], text,
                                   gloss_type, _tags(sense)) for text, gloss_type in sense.glosses]
            if not found:
                notes.add("word_without_jmdict_english", [s.id, s.characters], limit=40)
        elif s.type == "kana_vocabulary" and s.characters:
            entry = _kana_entry(lexicon, kana_index, s.characters, notes, s.id)
            reading = {katakana_to_hiragana(s.characters)}
            for sense in lexicon.entries[entry].senses if entry else ():
                if sense.applies_to_kanji == ("*",) and _applies(sense, set(), reading):
                    found += [(JMDICT, entry, sense.number, "kana", text, gloss_type,
                               _tags(sense)) for text, gloss_type in sense.glosses]
        for position, (source, entry, sense, lookup, text, gloss_type, tags) in enumerate(found):
            out.append({"subject": s.id, "position": position, "source": source,
                        "entry": entry, "sense": sense, "lookup": lookup, "gloss": text,
                        "gloss_type": gloss_type, "normalized": normalize_meaning(text),
                        "sense_tags": tags})
    return out
