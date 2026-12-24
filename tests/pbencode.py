"""The other direction of terrain/protowire.py, for tests only: a Subject back to the bytes the
fork's cache stores, so that a fixture cache can be made from hand-built subjects.

test_protowire.py checks this encoder against bytes that protoc itself produced, so the
decoder is never only tested against its own mirror image.
"""

from terrain import wanikani as wk


def varint(value):
    if value < 0:
        value += 1 << 64
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def key(number, wire_type):
    return varint(number << 3 | wire_type)


def field_varint(number, value):
    return key(number, 0) + varint(value)


def field_bytes(number, data):
    return key(number, 2) + varint(len(data)) + data


def field_text(number, text):
    return field_bytes(number, text.encode("utf-8"))


def field_packed(number, values):
    return field_bytes(number, b"".join(varint(v) for v in values)) if values else b""


def _number(names, name):
    return {v: k for k, v in names.items()}[name]


def encode_reading(r):
    out = field_text(wk.READING_TEXT, r.text) + field_varint(wk.READING_IS_PRIMARY, int(r.primary))
    if r.type is not None:
        out += field_varint(wk.READING_TYPE, _number(wk.READING_TYPES, r.type))
    return out


def encode_meaning(m):
    return (field_text(wk.MEANING_TEXT, m.text)
            + field_varint(wk.MEANING_TYPE, _number(wk.MEANING_TYPES, m.type)))


def encode_subject(s, extra=b""):
    """`extra` is appended inside the message: unknown fields the decoder must skip."""
    out = field_varint(wk.SUBJECT_ID, s.id) + field_varint(wk.SUBJECT_LEVEL, s.level)
    if s.characters:
        out += field_text(wk.SUBJECT_JAPANESE, s.characters)
    for r in s.readings:
        out += field_bytes(wk.SUBJECT_READINGS, encode_reading(r))
    for m in s.meanings:
        out += field_bytes(wk.SUBJECT_MEANINGS, encode_meaning(m))
    out += field_packed(wk.SUBJECT_COMPONENTS, s.components)
    if s.type == "radical":
        out += field_bytes(wk.SUBJECT_RADICAL, b"")
    elif s.type == "kanji":
        out += field_bytes(wk.SUBJECT_KANJI,
                           field_packed(wk.KANJI_VISUALLY_SIMILAR_IDS, s.visually_similar))
    else:
        out += field_bytes(wk.SUBJECT_VOCABULARY, field_packed(
            wk.VOCABULARY_PARTS_OF_SPEECH,
            # The fork has no number for a part of speech it does not know ("verbal noun"):
            # it drops it, so a cache never holds one (T5.1). Drop it here the same way.
            [_number(wk.PARTS_OF_SPEECH, p) for p in s.parts_of_speech
             if p in wk.FORK_PARTS_OF_SPEECH]))
    out += field_packed(wk.SUBJECT_AMALGAMATIONS, s.amalgamations)
    return out + extra
