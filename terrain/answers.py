"""T3a: each subject's answer lists and each word's parts of speech, as tables.

The first analysis on the terrain (terrain-fit) had to decode these from the cache itself, and
every consumer would: the sink's X1 detector compares a wrong reading and a wrong meaning with
every other item's (practice-sink TAXONOMY.md §4). They are WaniKani's content, so the file stays
private, as it already is for its relations.

A reading is `accepted` as the fork's AnswerChecker accepts it: a kanji's primary readings, and
every reading of a word. A kanji's other readings get OtherKanjiReading, a shake that marks the
answer neither right nor wrong. A meaning is `accepted` unless it is blacklisted, auxiliary ones
included: the checker takes them, though WaniKani does not show them.
"""

from .text import normalize_meaning, normalize_reading


def rows(subjects):
    """(subject_reading rows, subject_meaning rows, part_of_speech rows), in key order."""
    readings, meanings, parts = [], [], []
    for s in sorted(subjects, key=lambda s: s.id):
        for position, r in enumerate(s.readings):
            readings.append({
                "subject": s.id, "position": position, "reading": r.text,
                "hiragana": normalize_reading(r.text), "is_primary": r.primary,
                "reading_type": r.type, "accepted": r.primary or s.type != "kanji"})
        for position, m in enumerate(s.meanings):
            meanings.append({
                "subject": s.id, "position": position, "meaning": m.text, "meaning_type": m.type,
                "accepted": m.accepted, "normalized": normalize_meaning(m.text)})
        for position, p in enumerate(s.parts_of_speech):
            parts.append({"subject": s.id, "position": position, "part_of_speech": p})
    return readings, meanings, parts
