"""Japanese WordNet (wnja 2.0, as WN-LMF): which WaniKani words share a sense, and which have
opposed senses.

wnja groups Japanese words under the synsets of the Princeton WordNet (the ids are its synset
offsets, with an Interlingual Index id beside them). A LexicalEntry is one word: a lemma, its
other spellings (降りる also written 下りる) and its readings in kana, and its senses, one per
synset. Synset-level antonym links are carried over from the Princeton WordNet.

A WaniKani word is matched to entries by its characters and one of its readings, restricted to
the parts of speech WaniKani gives it. A word ending in する is matched to the noun's entry as
a verb, the way wnja files する verbs. Nothing is matched by spelling alone: wnja merges the
homographs of a lemma into one entry, so the reading is what keeps 大切 たいせつ ("important")
from being matched on another word's senses by accident, as far as wnja's own readings allow.
"""

import io
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass

from .text import normalize_reading

# WaniKani's parts of speech -> wnja's (n noun, v verb, a adjective, r adverb, x other).
POS = {
    "noun": ("n",), "proper_noun": ("n",), "pronoun": ("n",), "numeral": ("n",),
    "counter": ("n",), "suffix": ("n",), "prefix": ("n",), "no_adjective": ("n", "a"),
    "na_adjective": ("a", "n"), "i_adjective": ("a",), "adjective": ("a",), "adverb": ("r",),
    "godan_verb": ("v",), "ichidan_verb": ("v",), "transitive_verb": ("v",),
    "intransitive_verb": ("v",), "suru_verb": ("v",), "expression": ("x",),
    "conjunction": ("x",), "interjection": ("x",),
}


@dataclass(frozen=True)
class Entry:
    id: str
    lemma: str
    pos: str
    spellings: frozenset  # the lemma and its other written forms
    readings: frozenset  # in hiragana
    synsets: tuple


@dataclass(frozen=True)
class WordNet:
    entries: dict  # entry id -> Entry
    ili: dict  # synset id -> Interlingual Index id ("" where wnja gives none)
    antonyms: dict  # synset id -> tuple of synset ids
    by_spelling: dict  # written form -> tuple of entry ids


def parse(data):
    """A WordNet from the LMF file's bytes."""
    entries, ili, antonyms = {}, {}, defaultdict(set)
    for _, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag == "LexicalEntry":
            lemma = el.find("Lemma")
            forms = el.findall("Form")
            entries[el.get("id")] = Entry(
                id=el.get("id"), lemma=lemma.get("writtenForm"), pos=lemma.get("partOfSpeech"),
                spellings=frozenset([lemma.get("writtenForm")] + [
                    f.get("writtenForm") for f in forms if f.get("script") is None]),
                readings=frozenset(normalize_reading(f.get("writtenForm")) for f in forms
                                   if f.get("script") in ("hira", "kana")),
                synsets=tuple(sorted({s.get("synset") for s in el.findall("Sense")})))
            el.clear()
        elif el.tag == "Synset":
            ili[el.get("id")] = el.get("ili") or ""
            for r in el.findall("SynsetRelation"):
                if r.get("relType") == "antonym":
                    antonyms[el.get("id")].add(r.get("target"))
            el.clear()
    by_spelling = defaultdict(set)
    for e in entries.values():
        for spelling in e.spellings:
            by_spelling[spelling].add(e.id)
    return WordNet(entries, ili, {k: tuple(sorted(v)) for k, v in antonyms.items()},
                   {k: tuple(sorted(v)) for k, v in by_spelling.items()})


def load(path):
    with open(path, "rb") as f:
        return parse(f.read())


def match(wn, subject):
    """(how, entry ids) for a WaniKani word: `spelling_and_reading`, `suru_verb`, or
    (None, ()) when no entry has both its spelling and one of its readings."""
    chars = subject.characters or ""
    if subject.type != "vocabulary" or not chars or "〜" in chars:
        return None, ()
    allowed = {code for p in subject.parts_of_speech for code in POS.get(p, ())}
    readings = {normalize_reading(r.text) for r in subject.readings}

    def find(spelling, wanted, pos):
        return tuple(sorted(i for i in wn.by_spelling.get(spelling, ())
                            if wn.entries[i].pos in pos and wn.entries[i].readings & wanted))

    found = find(chars, readings, allowed)
    if found:
        return "spelling_and_reading", found
    if chars.endswith("する") and len(chars) > 2:
        stems = {r[:-2] for r in readings if r.endswith("する") and len(r) > 2}
        found = find(chars[:-2], stems, {"v"})
        if found:
            return "suru_verb", found
    return None, ()
