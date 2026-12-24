"""The kanji-level datasets T3 reads, each parsed from its file's text. SOURCES.md has their
terms; sources.lock.json pins each file.

- Kanjium: curated lists of kanji that look alike, mean something alike, or mean the
  opposite; and each kanji's phonetic component, with the component's readings.
- Yencken: the 10 nearest of each of 1,945 jōyō kanji by two similarity measures, and the
  similar kanji printed on White Rabbit Press's JLPT 3 flashcards.
- kanjidist: each jōyō kanji's nearest by the Kanjistat optimal-transport distance.
- KANJIDIC2: grade, stroke count, frequency, JLPT level and radical of each kanji, and (for
  T4a) its English meanings.
"""

import json
import zipfile

from .text import katakana_to_hiragana

PHONETIC_KINDS = {"Absolute phonetic": "absolute", "Single-reading phonetic": "single_reading",
                  "Mixed-reading phonetic": "mixed_reading"}


def _lines(text):
    return [line for line in text.splitlines() if line.strip() and not line.startswith("#")]


def kanjium_groups(text):
    """{kanji: the kanji it lists} from Kanjium's lookalikes, synonyms or antonyms file: a kanji,
    a tab, and a comma-separated list."""
    out = {}
    for line in _lines(text):
        kanji, _, listed = line.partition("\t")
        out[kanji] = tuple(x for x in listed.split(",") if x and x != kanji)
    return out


def kanjium_phonetic_of(text):
    """{kanji: its phonetic component}, from the fourth column of Kanjium's kanjidict.txt. The
    column is empty for a kanji Kanjium gives no phonetic."""
    out = {}
    for line in _lines(text):
        columns = line.split("\t")
        if len(columns) > 3 and columns[3]:
            out[columns[0]] = columns[3]
    return out


def kanjium_phonetics(text):
    """{phonetic: {"readings": its readings in hiragana, "kind": Kanjium's category}} from
    phonetics.txt: the component, its readings, how many kanji use it, and its category."""
    out = {}
    for line in _lines(text):
        phonetic, readings, _, kind = line.split("\t")
        out[phonetic] = {"readings": [katakana_to_hiragana(r) for r in readings.split("、") if r],
                         "kind": PHONETIC_KINDS.get(kind, kind)}
    return out


def nearest(text):
    """{pivot: [(neighbour, similarity)]} from one of Yencken's similarity sets: a pivot, then
    ten neighbour and similarity pairs, space-separated."""
    out = {}
    for line in _lines(text):
        parts = line.split()
        out[parts[0]] = [(parts[i], float(parts[i + 1])) for i in range(1, len(parts) - 1, 2)]
    return out


def flashcards(text):
    """[(card number, the card's kanji, the similar kanji printed on it)] from flashcards.csv."""
    out = []
    for line in _lines(text):
        number, kanji, similar = line.split()
        out.append((int(number), kanji, tuple(similar)))
    return out


def kanjidist(text):
    """{pivot: [(neighbour, distance)]} from kanjidist's JSON."""
    return {pivot: sorted(neighbours.items(), key=lambda kv: (kv[1], kv[0]))
            for pivot, neighbours in json.loads(text)["nearest"].items()}


def kanjidic2(characters):
    """{kanji: facts} from KANJIDIC2's characters, as jmdict-simplified gives them."""
    out = {}
    for c in characters:
        misc = c.get("misc", {})
        classical = [r["value"] for r in c.get("radicals", ()) if r["type"] == "classical"]
        groups = (c.get("readingMeaning") or {}).get("groups", ())
        out[c["literal"]] = {
            "grade": misc.get("grade"),
            "strokes": (misc.get("strokeCounts") or [None])[0],
            "frequency": misc.get("frequency"),
            "jlpt": misc.get("jlptLevel"),
            "radical": classical[0] if classical else None,
            "meanings": [m["value"] for g in groups for m in g.get("meanings", ())
                         if m.get("lang", "en") == "en"],
        }
    return out


def load_kanjidic2(path):
    with zipfile.ZipFile(path) as z:
        return kanjidic2(json.loads(z.read(z.namelist()[0]))["characters"])
