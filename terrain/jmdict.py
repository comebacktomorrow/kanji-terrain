"""JMdict, as jmdict-simplified's JSON: what the build reads of it, parsed once.

T2 reads each word's forms and their tags, for the irregular readings (alignment.py). T3 reads
each sense's cross-references: `antonym`, and `related`, which is JMdict's "see also". T4a
reads each sense's English glosses, with the spellings and readings the sense is restricted
to and its tags (dictionary.py).

A cross-reference names its target by spelling, reading, or both, and sometimes a sense. It is
followed only when exactly one entry fits (Lexicon.candidates); one that fits none or several is
reported, never guessed.
"""

import json
import zipfile
from collections import defaultdict
from dataclasses import dataclass

from .alignment import is_kanji, jmdict_tag_index

XREF_KINDS = ("antonym", "related")


@dataclass(frozen=True)
class Entry:
    id: str
    kanji: tuple  # its spellings
    kana: tuple  # its readings, as JMdict writes them
    # (kind, sense number from 1, the cross-reference as JMdict gives it, the spellings the
    # sense is restricted to, or ("*",) for all of them)
    xrefs: tuple
    senses: tuple = ()  # Sense, in JMdict's order
    common_kana: tuple = ()  # the readings JMdict marks common (its news1, ichi1, spec1, gai1)


@dataclass(frozen=True)
class Sense:
    number: int  # from 1
    applies_to_kanji: tuple  # the spellings it is restricted to, or ("*",)
    applies_to_kana: tuple  # the readings it is restricted to, or ("*",)
    part_of_speech: tuple  # JMdict's tags, as jmdict-simplified gives them (v5r, vi, ...)
    misc: tuple  # uk, arch, col, ...
    field: tuple
    dialect: tuple
    glosses: tuple  # (text, type): type is None, or literal, figurative, explanation, trademark


class Lexicon:
    def __init__(self, words):
        self.tags = jmdict_tag_index(words)
        self.entries = {}
        self.by_kanji = defaultdict(set)
        self.by_kana = defaultdict(set)
        for w in words:
            xrefs = tuple((kind, number, tuple(x), tuple(sense.get("appliesToKanji", ("*",))))
                          for number, sense in enumerate(w.get("sense", ()), 1)
                          for kind in XREF_KINDS for x in sense.get(kind, ()))
            senses = tuple(Sense(
                number, tuple(sense.get("appliesToKanji", ("*",))),
                tuple(sense.get("appliesToKana", ("*",))), tuple(sense.get("partOfSpeech", ())),
                tuple(sense.get("misc", ())), tuple(sense.get("field", ())),
                tuple(sense.get("dialect", ())),
                tuple((g["text"], g.get("type")) for g in sense.get("gloss", ())
                      if g.get("lang", "eng") == "eng"))
                for number, sense in enumerate(w.get("sense", ()), 1))
            entry = Entry(w["id"], tuple(k["text"] for k in w["kanji"]),
                          tuple(r["text"] for r in w["kana"]), xrefs, senses,
                          tuple(r["text"] for r in w["kana"] if r.get("common")))
            self.entries[entry.id] = entry
            for text in entry.kanji:
                self.by_kanji[text].add(entry.id)
            for text in entry.kana:
                self.by_kana[text].add(entry.id)

    def candidates(self, xref):
        """(the entry ids that fit, the spelling it names or None, the sense it names or None).
        jmdict-simplified writes [spelling, reading, sense], [spelling, reading], [spelling or
        reading, sense] or [spelling or reading]."""
        texts = [x for x in xref if isinstance(x, str)]
        sense = next((x for x in xref if isinstance(x, int)), None)
        if len(texts) == 2:
            return (self.by_kanji.get(texts[0], set()) & self.by_kana.get(texts[1], set()),
                    texts[0], sense)
        text = texts[0]
        named = text if any(is_kanji(ch) for ch in text) else None
        ids = self.by_kanji.get(text, set()) | self.by_kana.get(text, set())
        if len(ids) > 1 and named is None:
            # A reading alone points at the word written in kana, where there is one.
            ids = {i for i in ids if not self.entries[i].kanji} or ids
        return ids, named, sense


def load(path):
    """The Lexicon of jmdict-simplified's JSON zip."""
    with zipfile.ZipFile(path) as z:
        data = json.loads(z.read(z.namelist()[0]))
    return Lexicon(data["words"])
