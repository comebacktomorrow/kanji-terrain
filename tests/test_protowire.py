import unittest

from terrain import protowire as pw
from terrain.wanikani import Meaning, Reading, Subject, decode_subject
from tests.pbencode import encode_subject, field_varint, key, varint

# Bytes from `protoc --encode=proto.Subject` (libprotoc 35.1, the fork's wanikani_api.proto),
# from synthetic text-format messages. None of the text is WaniKani's.
#
# 20760 kanji with a slug, a document URL, a mnemonic in proto.Kanji and the visually-similar
# STRING (field 10) as well as the ids, and a large amalgamation id:
#   id 20760, level 12, japanese 未, readings み (primary, onyomi) and まつ (kunyomi),
#   meanings Not Yet / Still / Synthetic Wrong (primary, whitelist, blacklist),
#   components [20310], amalgamations [22020, 70000000000], similar ids [20770, 21190]
KANJI_WITH_EXTRAS = bytes.fromhex(
    "0898a201100c1a0e73796e7468657469632d736c7567221d68747470733a2f2f6578616d706c652e696e7661"
    "6c69642f6b616e6a692a03e69caa32090a03e381bf10011801320c0a06e381bee381a4100018023a0b0a074e"
    "6f742059657418013a090a055374696c6c18033a130a0f53796e7468657469632057726f6e6718044203d69e"
    "0152370a2573796e746865746963206d6e656d6f6e69632c206e6f742057616e694b616e6920746578745206"
    "e69cabe5a4ab5a06a2a201c6a501620984ac0180f8cce28402")
# 21930 vocabulary with an explanation and a context sentence (both synthetic):
#   reading まぜる (primary, no type), meaning To Mix Something, components [20620],
#   parts of speech [TRANSITIVE_VERB, ICHIDAN_VERB]
VOCABULARY_WITH_EXTRAS = bytes.fromhex(
    "08aaab01100c2a09e4baa4e3819ce3828b320d0a09e381bee3819ce3828b10013a140a10546f204d69782053"
    "6f6d657468696e67180142038ca1015a580a2873796e746865746963206578706c616e6174696f6e2c206e6f"
    "742057616e694b616e6920746578741a280a0fe59088e68890e381aee69687e380821215412073796e746865"
    "7469632073656e74656e63652e22020504")
# 22970 radical that is only an image: no japanese.
IMAGE_RADICAL = bytes.fromhex(
    "08bab301100c3a1b0a1753796e74686574696320496d616765205261646963616c18014a0d120973796e7468"
    "657469631801")
# Only the fields tests/pbencode.py writes, every reading's is_primary set, so the encoder's
# output can be compared byte for byte.
ENCODER_KANJI = bytes.fromhex(
    "0898a201100c2a03e69caa32090a03e381bf10011801320c0a06e38184e381be100018023a0b0a074e6f7420"
    "59657418013a090a055374696c6c18034203d69e0152085a06a2a201c6a501620384ac01")
ENCODER_VOCABULARY = bytes.fromhex(
    "08b8ad01100c2a09e4baa4e38198e3828b320d0a09e381bee38198e3828b10013a0f0a0b546f204265204d69"
    "78656418013a0c0a08546f20706f696e74180442038ca1015a0422020307")


class DecodeProtocBytes(unittest.TestCase):
    def test_kanji(self):
        s = decode_subject(KANJI_WITH_EXTRAS)
        self.assertEqual(s, Subject(
            id=20760, type="kanji", level=12, characters="未",
            readings=(Reading("み", True, "onyomi"), Reading("まつ", False, "kunyomi")),
            meanings=(Meaning("Not Yet", "primary"), Meaning("Still", "auxiliary_whitelist"),
                      Meaning("Synthetic Wrong", "blacklist")),
            components=(20310,), amalgamations=(22020, 70000000000), visually_similar=(20770, 21190)))

    def test_the_visually_similar_string_is_never_read(self):
        # Field 10 of proto.Kanji holds "末夫" here; only the ids of field 11 come through.
        self.assertEqual(decode_subject(KANJI_WITH_EXTRAS).visually_similar, (20770, 21190))

    def test_vocabulary(self):
        s = decode_subject(VOCABULARY_WITH_EXTRAS)
        self.assertEqual((s.id, s.type, s.level, s.characters), (21930, "vocabulary", 12, "交ぜる"))
        self.assertEqual(s.readings, (Reading("まぜる", True, None),))
        self.assertEqual(s.meanings, (Meaning("To Mix Something", "primary"),))
        self.assertEqual(s.components, (20620,))
        self.assertEqual(s.parts_of_speech, ("transitive_verb", "ichidan_verb"))

    def test_image_radical_has_no_characters(self):
        s = decode_subject(IMAGE_RADICAL)
        self.assertEqual((s.id, s.type, s.characters), (22970, "radical", None))
        self.assertEqual(s.meanings, (Meaning("Synthetic Image Radical", "primary"),))

    def test_vocabulary_without_readings_is_kana_vocabulary(self):
        kana = Subject(id=9000, type="vocabulary", level=1, characters="ある",
                       meanings=(Meaning("To Be", "primary"),))
        self.assertEqual(decode_subject(encode_subject(kana)).type, "kana_vocabulary")


class EncoderMatchesProtoc(unittest.TestCase):
    def test_kanji(self):
        s = Subject(id=20760, type="kanji", level=12, characters="未",
                    readings=(Reading("み", True, "onyomi"), Reading("いま", False, "kunyomi")),
                    meanings=(Meaning("Not Yet", "primary"),
                              Meaning("Still", "auxiliary_whitelist")),
                    components=(20310,), amalgamations=(22020,), visually_similar=(20770, 21190))
        self.assertEqual(encode_subject(s), ENCODER_KANJI)

    def test_vocabulary(self):
        s = Subject(id=22200, type="vocabulary", level=12, characters="交じる",
                    readings=(Reading("まじる", True, None),),
                    meanings=(Meaning("To Be Mixed", "primary"), Meaning("To point", "blacklist")),
                    components=(20620,), parts_of_speech=("intransitive_verb", "godan_verb"))
        self.assertEqual(encode_subject(s), ENCODER_VOCABULARY)


class WireRules(unittest.TestCase):
    def test_repeated_integers_arrive_packed_or_not(self):
        unpacked = (field_varint(1, 7) + field_varint(2, 1)
                    + field_varint(8, 134) + field_varint(8, 135)
                    + key(10, 2) + varint(0))
        self.assertEqual(decode_subject(unpacked).components, (134, 135))

    def test_unknown_fields_of_every_wire_type_are_skipped(self):
        s = Subject(id=1, type="radical", level=1, characters="一",
                    meanings=(Meaning("One Stroke", "primary"),))
        extra = (key(99, 0) + varint(5) + key(98, 1) + b"\x00" * 8
                 + key(97, 2) + varint(3) + b"abc" + key(96, 5) + b"\x00" * 4)
        self.assertEqual(decode_subject(encode_subject(s, extra)), s)

    def test_signed_int64(self):
        self.assertEqual(pw.signed64((1 << 64) - 1), -1)
        self.assertEqual(list(pw.varints(8, pw.LEN, varint(-2) + varint(3))), [-2, 3])

    def test_truncated_input_raises(self):
        for cut in (1, 5, len(ENCODER_KANJI) - 1):
            with self.subTest(cut=cut), self.assertRaises(pw.DecodeError):
                decode_subject(ENCODER_KANJI[:cut])

    def test_a_string_field_with_the_wrong_wire_type_raises(self):
        with self.assertRaises(pw.DecodeError):
            decode_subject(field_varint(1, 7) + field_varint(2, 1) + field_varint(5, 3)
                           + key(10, 2) + varint(0))

    def test_a_subject_must_have_exactly_one_type(self):
        with self.assertRaises(pw.DecodeError):
            decode_subject(field_varint(1, 7) + field_varint(2, 1))
        with self.assertRaises(pw.DecodeError):
            decode_subject(field_varint(1, 7) + field_varint(2, 1)
                           + key(9, 2) + varint(0) + key(10, 2) + varint(0))


if __name__ == "__main__":
    unittest.main()
