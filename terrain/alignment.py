"""T2: reading alignment. Which kana of each WaniKani word belong to which kanji, whether the
word's reading is irregular, and where a kanji's reading changes in the word.

WaniKani does not provide this. JmdictFurigana does, for JMdict's words: WaniKani words are
looked up by (characters, reading), and a word that cannot be found is reported, never split
by guesswork (BRIEF.md §6 T2). Each segment is then explained from WaniKani's own readings of
its kanji: which reading it is, of which type, and what changed at its edges (rendaku,
handakuten, sokuon). JMdict's tags say which readings are irregular (gikun: jukujikun; ateji).

It serves TAXONOMY.md's R4 (rendaku), R5 (sound change at a boundary), R10 (another reading of
the same type) and R12 (reading an irregular word kanji by kanji).
"""

import json
import zipfile
from collections import defaultdict

from .relations import Relation
from .text import katakana_to_hiragana, normalize_reading

# A word is looked up in JmdictFurigana in these ways, in this order; the first that works is
# recorded as the word's `method`. Every way keeps all of the word's characters and kana.
METHODS = ("exact", "kana_insensitive", "without_affix_marker", "outer_kana_apart")

VOICED = {"か": "が", "き": "ぎ", "く": "ぐ", "け": "げ", "こ": "ご", "さ": "ざ", "し": "じ",
          "す": "ず", "せ": "ぜ", "そ": "ぞ", "た": "だ", "ち": "ぢ", "つ": "づ", "て": "で",
          "と": "ど", "は": "ば", "ひ": "び", "ふ": "ぶ", "へ": "べ", "ほ": "ぼ"}
VOICED_AS_WRITTEN = {"ち": "じ", "つ": "ず"}  # 世界中 せかいじゅう: modern spelling of ぢ, づ
HANDAKUTEN = {"は": "ぱ", "ひ": "ぴ", "ふ": "ぷ", "へ": "ぺ", "ほ": "ぽ"}
SOKUON_BEFORE = {"く", "き", "ち", "つ"}  # the final mora that becomes っ: がく → がっこう
TYPE_ORDER = {"onyomi": 0, "kunyomi": 1, "nanori": 2, None: 3}


def is_kanji(ch):
    return "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿" or ch in "々〆ヶ" or (
        "\U00020000" <= ch <= "\U0003134f")


def is_kana(ch):
    return "ぁ" <= ch <= "ヿ"


def load_furigana(path):
    """furigana_index() of JmdictFurigana's JSON zip."""
    with zipfile.ZipFile(path) as z:
        entries = json.loads(z.read(z.namelist()[0]).decode("utf-8-sig"))
    return furigana_index(entries)


def furigana_index(entries):
    """Two lookups of the same entries, each value {"reading", "segments": [(ruby, rt or
    None)]}. `exact` is keyed by (text, reading) as JMdict spells it. `folded` is keyed by
    (text, reading in hiragana): JMdict also lists katakana spellings of many readings (上がる
    as アガる), so where several fold together, the one spelled in hiragana is kept."""
    exact, folded = {}, {}
    for e in entries:
        value = {"reading": e["reading"],
                 "segments": [(seg["ruby"], seg.get("rt")) for seg in e["furigana"]]}
        exact.setdefault((e["text"], e["reading"]), value)
        key = (e["text"], katakana_to_hiragana(e["reading"]))
        current = folded.get(key)
        if current is None or (current["reading"] != key[1] and e["reading"] == key[1]):
            folded[key] = value
    return {"exact": exact, "folded": folded}


def jmdict_tag_index(words):
    """(kanji text, reading in hiragana) -> {"ids", "kanji_tags", "kana_tags"} from JMdict's
    words (jmdict.Lexicon builds it), for the words' irregular-reading tags."""
    index = defaultdict(lambda: {"ids": set(), "kanji_tags": set(), "kana_tags": set()})
    for w in words:
        for k in w["kanji"]:
            for r in w["kana"]:
                if r["appliesToKanji"] != ["*"] and k["text"] not in r["appliesToKanji"]:
                    continue
                entry = index[(k["text"], katakana_to_hiragana(r["text"]))]
                entry["ids"].add(w["id"])
                entry["kanji_tags"] |= set(k["tags"])
                entry["kana_tags"] |= set(r["tags"])
    return dict(index)


def _edge_forms(reading):
    """(form, changes): the shapes a kanji's reading takes at a word boundary, fewest changes
    first. Rendaku voices the first mora, handakuten turns h- into p-, sokuon makes the last
    mora a small っ, or adds one after a one-mora reading (三つ みっつ, 八つ やっつ)."""
    starts = [(reading, [])]
    first = reading[:1]
    if first in VOICED:
        starts.append((VOICED[first] + reading[1:], ["rendaku"]))
    if first in VOICED_AS_WRITTEN:
        starts.append((VOICED_AS_WRITTEN[first] + reading[1:], ["rendaku"]))
    if first in HANDAKUTEN:
        starts.append((HANDAKUTEN[first] + reading[1:], ["handakuten"]))
    forms = []
    for form, changes in starts:
        forms.append((form, changes))
        if len(form) >= 2 and form[-1] in SOKUON_BEFORE:
            forms.append((form[:-1] + "っ", changes + ["sokuon"]))
        elif len(form) == 1:
            forms.append((form + "っ", changes + ["sokuon"]))
    return forms


def explain(kana, kanji):
    """The kanji's reading this segment's kana comes from: (base reading, type, changes), or
    None when none of WaniKani's readings of the kanji explains it."""
    best = None
    for r in kanji.readings:
        base = normalize_reading(r.text)
        for form, changes in _edge_forms(base):
            if form != kana:
                continue
            rank = (len(changes), not r.primary, TYPE_ORDER.get(r.type, 3), base)
            if best is None or rank < best[0]:
                best = (rank, base, r.type, changes)
    return None if best is None else best[1:]


def _lookup(furigana, characters, reading):
    """Find a word in JmdictFurigana: (method, segments, jmdict key), or None."""
    hira = normalize_reading(reading)
    exact, folded = furigana["exact"], furigana["folded"]
    if (characters, reading) in exact:
        return "exact", exact[(characters, reading)]["segments"], (characters, hira)
    if (characters, hira) in folded:
        return "kana_insensitive", folded[(characters, hira)]["segments"], (characters, hira)
    bare = characters.strip("〜")
    if bare != characters and (bare, hira) in folded:
        return "without_affix_marker", folded[(bare, hira)]["segments"], (bare, hira)
    # Outer kana apart: a leading or trailing kana run is its own segment in any alignment
    # (放送する: 放送 + する; ふじ山: ふじ + 山).
    lead = next((i for i, ch in enumerate(bare) if not is_kana(ch)), len(bare))
    trail = next((i for i, ch in enumerate(reversed(bare)) if not is_kana(ch)), len(bare))
    head, core, tail = bare[:lead], bare[lead:len(bare) - trail], bare[len(bare) - trail:]
    head_kana, tail_kana = katakana_to_hiragana(head), katakana_to_hiragana(tail)
    if core and (head or tail) and hira.startswith(head_kana) and hira.endswith(tail_kana):
        core_reading = hira[len(head_kana):len(hira) - len(tail_kana)]
        if core_reading and (core, core_reading) in folded:
            segments = ([(head, None)] if head else []) + folded[(core, core_reading)][
                "segments"] + ([(tail, None)] if tail else [])
            return "outer_kana_apart", segments, (core, core_reading)
    return None


def _irregular(tags, rows):
    """JMdict's word-level tags, and JmdictFurigana keeping several kanji under one reading."""
    irregular = set()
    if tags and "gikun" in tags["kana_tags"]:
        irregular.add("jukujikun")
    if tags and "ateji" in tags["kanji_tags"]:
        irregular.add("ateji")
    if any(row["kind"] == "kanji_group" for row in rows):
        irregular.add("kanji_group")
    return sorted(irregular)


def align(subjects, furigana, jmdict_tags, notes):
    """Rows for `word_reading` (one per WaniKani vocabulary reading) and `alignment` (one per
    segment of each aligned reading)."""
    kanji_by_char = {s.characters: s for s in subjects if s.type == "kanji" and s.characters}
    words, segments = [], []
    for s in sorted(subjects, key=lambda s: s.id):
        if s.type != "vocabulary" or not s.characters:
            continue
        seen = set()
        for r in s.readings:
            if r.text in seen:
                continue
            seen.add(r.text)
            hira = normalize_reading(r.text)
            found = _lookup(furigana, s.characters, r.text)
            rows = _segments(s, r.text, found[1], kanji_by_char) if found else None
            if found and rows is None:
                notes.add("alignment_does_not_add_up", [s.id, s.characters, r.text])
            if rows is None:
                notes.add("reading_not_aligned", [s.id, s.characters, r.text], limit=400)
                method, rows = None, []
                # JMdict may still know the word, and whether its reading is irregular.
                lookup = next((k for k in ((s.characters, hira), (s.characters.strip("〜"), hira))
                               if k in jmdict_tags), None)
            else:
                method, lookup = found[0], found[2]
            tags = jmdict_tags.get(lookup) if lookup else None
            words.append({
                "subject": s.id, "reading": r.text, "aligned": bool(rows), "method": method,
                "irregular": _irregular(tags, rows),
                "jmdict": sorted(tags["ids"]) if tags else [],
                "sources": sorted({"wanikani"} | ({"jmdict_furigana"} if rows else set())
                                  | ({"jmdict"} if tags else set())),
                # (spelling, reading in hiragana) as JMdict was searched: T4a's dictionary.py
                # tests each sense's restrictions against it. Not stored in the file.
                "lookup": lookup if tags else None,
            })
            segments += rows
    return words, segments


def reading_agreement(relations, segments):
    """`shared_kanji` with each shared kanji's readings in the two words (BRIEF.md T3a): the
    readings of that kanji among WaniKani's (the segments' `base_reading`, so がみ counts as
    かみ), and whether the words agree. `same` when they share one, `other` when neither reading
    of it is the other's, `unknown` when either word has none: it did not align, the kanji is in
    a kanji_group, or no reading of WaniKani's explains its kana. Other relations pass through."""
    readings = defaultdict(set)  # (word, kanji) -> base readings
    for s in segments:
        if s["kind"] == "kanji" and s["kanji"] is not None and s["base_reading"]:
            readings[(s["subject"], s["kanji"])].add(s["base_reading"])
    out = []
    for r in relations:
        if r.type != "shared_kanji":
            out.append(r)
            continue
        via = []
        for v in r.evidence["via"]:
            a = readings.get((r.a, v["subject"]), set())
            b = readings.get((r.b, v["subject"]), set())
            via.append(dict(v, reading_agreement="unknown" if not a or not b
                            else "same" if a & b else "other",
                            a_readings=sorted(a), b_readings=sorted(b)))
        out.append(Relation(r.a, r.b, r.type, dict(r.evidence, via=via), r.sources))
    return out


def _segments(subject, reading, raw, kanji_by_char):
    """The alignment rows of one word reading, or None if the segments do not add up to the
    word's characters and reading."""
    rows, previous_kanji = [], None
    for position, (ruby, rt) in enumerate(raw):
        kana = normalize_reading(rt if rt is not None else ruby)
        kanji_chars = [ch for ch in ruby if is_kanji(ch)]
        if rt is None and not kanji_chars:
            kind, kanji = "kana", None
        elif len(kanji_chars) == 1 and len(ruby) == 1:
            kind = "kanji"
            kanji = previous_kanji if ruby == "々" else kanji_by_char.get(ruby)
        else:
            kind, kanji = "kanji_group", None
        explained = explain(kana, kanji) if kind == "kanji" and kanji else None
        rows.append({
            "subject": subject.id, "reading": reading, "position": position,
            "characters": ruby, "kana": kana, "kind": kind,
            "kanji": kanji.id if kanji else None,
            "base_reading": explained[0] if explained else None,
            "reading_type": explained[1] if explained else None,
            "changes": explained[2] if explained else None,
        })
        previous_kanji = kanji if kind == "kanji" else None
    if "".join(r["characters"] for r in rows) != subject.characters.strip("〜"):
        return None
    if "".join(r["kana"] for r in rows) != normalize_reading(reading):
        return None
    return rows
