"""Stand-ins for everything a build reads besides the cache, so tests need no download.

The Wiktionary snapshot has the shape of the real one (sources/wiktionary-ja-vp-*.json) with
five pages written here: only the {{ja-vp}} calls matter, and they name real pairs. One page
puts a wrong pair (下げる/下りる) outside its Japanese section, where it must not be read.

FURIGANA and JMDICT_WORDS are excerpts, for the fixture's words only, taken on 2026-09-24:
JmdictFurigana 2.3.1+2026-08-25 (CC BY-SA, derived from JMdict), and JMdict (copyright the
Electronic Dictionary Research and Development Group, CC BY-SA 4.0) as jmdict-simplified
3.6.2+20260921173324, cut to each word's forms and tags and each sense's cross-references
(`related`, `antonym`) and the spellings it applies to. JMDICT_GLOSSES adds, for four entries,
each sense's English glosses and tags (T4a's dictionary English): 上る/登る/昇る, whose senses
are restricted to some of its spellings; 早い/速い, likewise; 放送, which 放送する is matched
through; and 大人. The T3 datasets' excerpts are in tests/fixture_wider.py.
"""

import hashlib

import copy
import functools

from terrain import alignment, build, jmdict, kanji_sources, layout, store, wider, wiktionary
from terrain import wordnet
from tests import fixture_atlas, fixture_embeddings, fixture_kanjivg, fixture_kanjivg_strokes, fixture_subjects
from tests import fixture_wider as fw

WIKTIONARY_SNAPSHOT = {
    "api": "fixture",
    "pages": [
        {"title": "出す", "revid": 101,
         "text": "==Japanese==\n===Verb===\n{{ja-vp|出す|出る|だす|でる}}\n"},
        {"title": "あげる", "revid": 102,
         "text": "==Japanese==\n===Verb===\n{{ja-vp|上げる|上がる|あげる|あがる}}\n"},
        {"title": "越す", "revid": 103,
         "text": "==Japanese==\n===Verb===\n{{ja-vp|越す|越える|こす|こえる}}\n"},
        {"title": "教える", "revid": 104,
         "text": "==Japanese==\n===Verb===\n{{ja-vp|教える|教わる}}\n"},
        {"title": "下げる", "revid": 105,
         "text": "==English==\n{{ja-vp|下げる|下りる}}\n==Japanese==\nNo pair here.\n"},
    ],
}
WIKTIONARY_PAIRS = wiktionary.verb_pairs(WIKTIONARY_SNAPSHOT)

FURIGANA = [
    {"text": "アメリカ人", "reading": "アメリカじん", "furigana": [{"ruby": "アメリカ"}, {"ruby": "人", "rt": "じん"}]},
    {"text": "三つ", "reading": "みっつ", "furigana": [{"ruby": "三", "rt": "みっ"}, {"ruby": "つ"}]},
    {"text": "上", "reading": "うえ", "furigana": [{"ruby": "上", "rt": "うえ"}]},
    {"text": "上がる", "reading": "あがる", "furigana": [{"ruby": "上", "rt": "あ"}, {"ruby": "がる"}]},
    {"text": "上げる", "reading": "あげる", "furigana": [{"ruby": "上", "rt": "あ"}, {"ruby": "げる"}]},
    {"text": "上る", "reading": "のぼる", "furigana": [{"ruby": "上", "rt": "のぼ"}, {"ruby": "る"}]},
    {"text": "下", "reading": "した", "furigana": [{"ruby": "下", "rt": "した"}]},
    {"text": "下がる", "reading": "さがる", "furigana": [{"ruby": "下", "rt": "さ"}, {"ruby": "がる"}]},
    {"text": "下げる", "reading": "さげる", "furigana": [{"ruby": "下", "rt": "さ"}, {"ruby": "げる"}]},
    {"text": "下りる", "reading": "おりる", "furigana": [{"ruby": "下", "rt": "お"}, {"ruby": "りる"}]},
    {"text": "下る", "reading": "くだる", "furigana": [{"ruby": "下", "rt": "くだ"}, {"ruby": "る"}]},
    {"text": "交じる", "reading": "まじる", "furigana": [{"ruby": "交", "rt": "ま"}, {"ruby": "じる"}]},
    {"text": "交ぜる", "reading": "まぜる", "furigana": [{"ruby": "交", "rt": "ま"}, {"ruby": "ぜる"}]},
    {"text": "交わる", "reading": "まじわる", "furigana": [{"ruby": "交", "rt": "まじ"}, {"ruby": "わる"}]},
    {"text": "人", "reading": "にん", "furigana": [{"ruby": "人", "rt": "にん"}]},
    {"text": "以外", "reading": "いがい", "furigana": [{"ruby": "以", "rt": "い"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "例外", "reading": "れいがい", "furigana": [{"ruby": "例", "rt": "れい"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "出かける", "reading": "でかける", "furigana": [{"ruby": "出", "rt": "で"}, {"ruby": "かける"}]},
    {"text": "出す", "reading": "だす", "furigana": [{"ruby": "出", "rt": "だ"}, {"ruby": "す"}]},
    {"text": "出る", "reading": "でる", "furigana": [{"ruby": "出", "rt": "で"}, {"ruby": "る"}]},
    {"text": "圏外", "reading": "けんがい", "furigana": [{"ruby": "圏", "rt": "けん"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "在外", "reading": "ざいがい", "furigana": [{"ruby": "在", "rt": "ざい"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "外", "reading": "そと", "furigana": [{"ruby": "外", "rt": "そと"}]},
    {"text": "外す", "reading": "はずす", "furigana": [{"ruby": "外", "rt": "はず"}, {"ruby": "す"}]},
    {"text": "外れ", "reading": "はずれ", "furigana": [{"ruby": "外", "rt": "はず"}, {"ruby": "れ"}]},
    {"text": "外れる", "reading": "はずれる", "furigana": [{"ruby": "外", "rt": "はず"}, {"ruby": "れる"}]},
    {"text": "外交", "reading": "がいこう", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "交", "rt": "こう"}]},
    {"text": "外交官", "reading": "がいこうかん", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "交", "rt": "こう"}, {"ruby": "官", "rt": "かん"}]},
    {"text": "外人", "reading": "がいじん", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "人", "rt": "じん"}]},
    {"text": "外側", "reading": "そとがわ", "furigana": [{"ruby": "外", "rt": "そと"}, {"ruby": "側", "rt": "がわ"}]},
    {"text": "外務大臣", "reading": "がいむだいじん", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "務", "rt": "む"}, {"ruby": "大", "rt": "だい"}, {"ruby": "臣", "rt": "じん"}]},
    {"text": "外国", "reading": "がいこく", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "国", "rt": "こく"}]},
    {"text": "外国人", "reading": "がいこくじん", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "国", "rt": "こく"}, {"ruby": "人", "rt": "じん"}]},
    {"text": "外堀", "reading": "そとぼり", "furigana": [{"ruby": "外", "rt": "そと"}, {"ruby": "堀", "rt": "ぼり"}]},
    {"text": "外来", "reading": "がいらい", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "来", "rt": "らい"}]},
    {"text": "外来語", "reading": "がいらいご", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "来", "rt": "らい"}, {"ruby": "語", "rt": "ご"}]},
    {"text": "外観", "reading": "がいかん", "furigana": [{"ruby": "外", "rt": "がい"}, {"ruby": "観", "rt": "かん"}]},
    {"text": "外面", "reading": "そとづら", "furigana": [{"ruby": "外", "rt": "そと"}, {"ruby": "面", "rt": "づら"}]},
    {"text": "大人", "reading": "おとな", "furigana": [{"ruby": "大人", "rt": "おとな"}]},
    {"text": "学校", "reading": "がっこう", "furigana": [{"ruby": "学", "rt": "がっ"}, {"ruby": "校", "rt": "こう"}]},
    {"text": "対外", "reading": "たいがい", "furigana": [{"ruby": "対", "rt": "たい"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "意外", "reading": "いがい", "furigana": [{"ruby": "意", "rt": "い"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "愛", "reading": "あい", "furigana": [{"ruby": "愛", "rt": "あい"}]},
    {"text": "愛する", "reading": "あいする", "furigana": [{"ruby": "愛", "rt": "あい"}, {"ruby": "する"}]},
    {"text": "手紙", "reading": "てがみ", "furigana": [{"ruby": "手", "rt": "て"}, {"ruby": "紙", "rt": "がみ"}]},
    {"text": "挙がる", "reading": "あがる", "furigana": [{"ruby": "挙", "rt": "あ"}, {"ruby": "がる"}]},
    {"text": "挙げる", "reading": "あげる", "furigana": [{"ruby": "挙", "rt": "あ"}, {"ruby": "げる"}]},
    {"text": "放送", "reading": "ほうそう", "furigana": [{"ruby": "放", "rt": "ほう"}, {"ruby": "送", "rt": "そう"}]},
    {"text": "早々", "reading": "そうそう", "furigana": [{"ruby": "早", "rt": "そう"}, {"ruby": "々", "rt": "そう"}]},
    {"text": "早々", "reading": "はやばや", "furigana": [{"ruby": "早", "rt": "はや"}, {"ruby": "々", "rt": "ばや"}]},
    {"text": "早い", "reading": "はやい", "furigana": [{"ruby": "早", "rt": "はや"}, {"ruby": "い"}]},
    {"text": "案外", "reading": "あんがい", "furigana": [{"ruby": "案", "rt": "あん"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "欄外", "reading": "らんがい", "furigana": [{"ruby": "欄", "rt": "らん"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "海外", "reading": "かいがい", "furigana": [{"ruby": "海", "rt": "かい"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "町外れ", "reading": "まちはずれ", "furigana": [{"ruby": "町", "rt": "まち"}, {"ruby": "外", "rt": "はず"}, {"ruby": "れ"}]},
    {"text": "疎外", "reading": "そがい", "furigana": [{"ruby": "疎", "rt": "そ"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "発表", "reading": "はっぴょう", "furigana": [{"ruby": "発", "rt": "はっ"}, {"ruby": "表", "rt": "ぴょう"}]},
    {"text": "紫外線", "reading": "しがいせん", "furigana": [{"ruby": "紫", "rt": "し"}, {"ruby": "外", "rt": "がい"}, {"ruby": "線", "rt": "せん"}]},
    {"text": "越える", "reading": "こえる", "furigana": [{"ruby": "越", "rt": "こ"}, {"ruby": "える"}]},
    {"text": "越す", "reading": "こす", "furigana": [{"ruby": "越", "rt": "こ"}, {"ruby": "す"}]},
    {"text": "速い", "reading": "はやい", "furigana": [{"ruby": "速", "rt": "はや"}, {"ruby": "い"}]},
    {"text": "郊外", "reading": "こうがい", "furigana": [{"ruby": "郊", "rt": "こう"}, {"ruby": "外", "rt": "がい"}]},
    {"text": "除外", "reading": "じょがい", "furigana": [{"ruby": "除", "rt": "じょ"}, {"ruby": "外", "rt": "がい"}]},
]
JMDICT_WORDS = [
    {"id": "1018890", "kanji": [{"text": "アメリカ人", "tags": []}], "kana": [{"text": "アメリカじん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1150410", "kanji": [{"text": "愛", "tags": []}], "kana": [{"text": "あい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["愛する"]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["アガペー", 1]]}, {"appliesToKanji": ["*"]}]},
    {"id": "1150450", "kanji": [{"text": "愛する", "tags": []}], "kana": [{"text": "あいする", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1154820", "kanji": [{"text": "案外", "tags": []}], "kana": [{"text": "あんがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1155090", "kanji": [{"text": "以外", "tags": []}], "kana": [{"text": "いがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1156410", "kanji": [{"text": "意外", "tags": []}], "kana": [{"text": "いがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1175300", "kanji": [{"text": "越す", "tags": []}, {"text": "超す", "tags": []}], "kana": [{"text": "こす", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["お越し"]]}]},
    {"id": "1184140", "kanji": [{"text": "下", "tags": []}], "kana": [{"text": "した", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["下取り"]]}, {"appliesToKanji": ["*"], "related": [["下準備"]]}]},
    {"id": "1184160", "kanji": [{"text": "下がる", "tags": []}, {"text": "下る", "tags": ["io"]}, {"text": "退がる", "tags": ["sK"]}], "kana": [{"text": "さがる", "tags": [], "appliesToKanji": ["*"]}, {"text": "サガる", "tags": [], "appliesToKanji": []}], "sense": [{"appliesToKanji": ["*"], "antonym": [["上がる", 1]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["サガリ", 6]]}]},
    {"id": "1184170", "kanji": [{"text": "下げる", "tags": []}], "kana": [{"text": "さげる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["出来役"]]}]},
    {"id": "1184450", "kanji": [{"text": "下る", "tags": []}, {"text": "降る", "tags": []}], "kana": [{"text": "くだる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["腹が下る"]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1201260", "kanji": [{"text": "海外", "tags": []}], "kana": [{"text": "かいがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1203250", "kanji": [{"text": "外", "tags": []}], "kana": [{"text": "そと", "tags": [], "appliesToKanji": ["*"]}, {"text": "と", "tags": ["ok"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "antonym": [["うち", 6]]}]},
    {"id": "1203270", "kanji": [{"text": "外す", "tags": []}], "kana": [{"text": "はずす", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "antonym": [["当たる", 1]]}, {"appliesToKanji": ["*"]}]},
    {"id": "1203300", "kanji": [{"text": "外れ", "tags": []}], "kana": [{"text": "はずれ", "tags": [], "appliesToKanji": ["*"]}, {"text": "ハズレ", "tags": [], "appliesToKanji": []}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1203310", "kanji": [{"text": "外れる", "tags": []}], "kana": [{"text": "はずれる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1203460", "kanji": [{"text": "外観", "tags": []}], "kana": [{"text": "がいかん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1203540", "kanji": [{"text": "外交", "tags": []}], "kana": [{"text": "がいこう", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1203560", "kanji": [{"text": "外交官", "tags": []}], "kana": [{"text": "がいこうかん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1203620", "kanji": [{"text": "外国", "tags": []}], "kana": [{"text": "がいこく", "tags": [], "appliesToKanji": ["*"]}, {"text": "そとぐに", "tags": ["ok"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1203650", "kanji": [{"text": "外国人", "tags": []}], "kana": [{"text": "がいこくじん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["内国人"]]}]},
    {"id": "1203850", "kanji": [{"text": "外人", "tags": []}], "kana": [{"text": "がいじん", "tags": [], "appliesToKanji": ["*"]}, {"text": "ガイジン", "tags": ["sk"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["外国人"]]}, {"appliesToKanji": ["*"]}]},
    {"id": "1204120", "kanji": [{"text": "外堀", "tags": []}, {"text": "外濠", "tags": []}, {"text": "外壕", "tags": ["rK"]}], "kana": [{"text": "そとぼり", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1204150", "kanji": [{"text": "外務大臣", "tags": []}], "kana": [{"text": "がいむだいじん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1204160", "kanji": [{"text": "外面", "tags": []}, {"text": "外づら", "tags": ["sK"]}], "kana": [{"text": "がいめん", "tags": [], "appliesToKanji": ["*"]}, {"text": "そとづら", "tags": [], "appliesToKanji": ["*"]}, {"text": "げめん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1204240", "kanji": [{"text": "外来", "tags": []}], "kana": [{"text": "がいらい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["外来患者"]]}]},
    {"id": "1204260", "kanji": [{"text": "外来語", "tags": []}], "kana": [{"text": "がいらいご", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1206730", "kanji": [{"text": "学校", "tags": []}, {"text": "學校", "tags": ["sK"]}], "kana": [{"text": "がっこう", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1257090", "kanji": [{"text": "圏外", "tags": []}], "kana": [{"text": "けんがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["圏内"]]}]},
    {"id": "1271700", "kanji": [{"text": "交わる", "tags": []}], "kana": [{"text": "まじわる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1282490", "kanji": [{"text": "郊外", "tags": []}], "kana": [{"text": "こうがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1290310", "kanji": [{"text": "混ぜる", "tags": []}, {"text": "交ぜる", "tags": []}, {"text": "雑ぜる", "tags": ["iK"]}], "kana": [{"text": "まぜる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1296430", "kanji": [{"text": "在外", "tags": []}], "kana": [{"text": "ざいがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1299740", "kanji": [{"text": "三つ", "tags": []}, {"text": "３つ", "tags": []}], "kana": [{"text": "みっつ", "tags": [], "appliesToKanji": ["*"]}, {"text": "みつ", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1311680", "kanji": [{"text": "紫外線", "tags": []}], "kana": [{"text": "しがいせん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1327720", "kanji": [{"text": "手紙", "tags": []}], "kana": [{"text": "てがみ", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1338180", "kanji": [{"text": "出す", "tags": []}], "kana": [{"text": "だす", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["あぶり出す", "あぶりだす"]]}, {"appliesToKanji": ["*"], "related": [["手紙を出す"]]}, {"appliesToKanji": ["*"], "related": [["声を出す"]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["飛び出す", "とびだす・1", 1]]}, {"appliesToKanji": ["*"], "related": [["歌いだす", "うたいだす"]]}]},
    {"id": "1338240", "kanji": [{"text": "出る", "tags": []}], "kana": [{"text": "でる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "antonym": [["入る", "はいる・1", 1]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1345650", "kanji": [{"text": "除外", "tags": []}], "kana": [{"text": "じょがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1352130", "kanji": [{"text": "上", "tags": []}], "kana": [{"text": "うえ", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["父上"]]}, {"appliesToKanji": ["*"]}]},
    {"id": "1352290", "kanji": [{"text": "上がる", "tags": []}, {"text": "上る", "tags": ["io"]}, {"text": "騰がる", "tags": ["rK"]}, {"text": "上ル", "tags": ["sK"]}], "kana": [{"text": "あがる", "tags": [], "appliesToKanji": ["*"]}, {"text": "アガる", "tags": ["sk"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["揚がる", 5]], "antonym": [["下がる", 1]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["揚がる", 6]]}, {"appliesToKanji": ["*"], "related": [["揚がる", 7]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["揚がる", 8]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["揚がる", 9]]}, {"appliesToKanji": ["*"], "related": [["挙がる", 5]]}, {"appliesToKanji": ["*"], "related": [["出来上がる", 1]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1352320", "kanji": [{"text": "上げる", "tags": []}, {"text": "騰げる", "tags": ["sK"]}], "kana": [{"text": "あげる", "tags": [], "appliesToKanji": ["*"]}, {"text": "アゲる", "tags": ["sk"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["手を上げる", 1], ["挙げる", 9]], "antonym": [["下げる", 2]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["挙げる", 11]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["声を上げる", 1], ["挙げる", 10]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["髪を上げる"]]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["作り上げる", 1]]}, {"appliesToKanji": ["*"], "related": [["申し上げる", 2]]}]},
    {"id": "1352570", "kanji": [{"text": "上る", "tags": []}, {"text": "登る", "tags": []}, {"text": "昇る", "tags": []}], "kana": [{"text": "のぼる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["上る", "登る"]}, {"appliesToKanji": ["上る", "昇る"]}, {"appliesToKanji": ["上る"]}, {"appliesToKanji": ["昇る"]}, {"appliesToKanji": ["上る"]}, {"appliesToKanji": ["上る"]}, {"appliesToKanji": ["上る"]}, {"appliesToKanji": ["上る"]}]},
    {"id": "1396710", "kanji": [{"text": "疎外", "tags": []}, {"text": "疏外", "tags": ["rK"]}], "kana": [{"text": "そがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1404975", "kanji": [{"text": "早い", "tags": []}, {"text": "速い", "tags": []}, {"text": "疾い", "tags": ["rK"]}, {"text": "捷い", "tags": ["rK"]}, {"text": "迅い", "tags": ["sK"]}], "kana": [{"text": "はやい", "tags": [], "appliesToKanji": ["*"]}, {"text": "はえー", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "はっやい", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "はっやーい", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "はやーい", "tags": ["sk"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["早い"]}, {"appliesToKanji": ["早い"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1409880", "kanji": [{"text": "対外", "tags": []}], "kana": [{"text": "たいがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1414170", "kanji": [{"text": "大人", "tags": []}], "kana": [{"text": "おとな", "tags": ["gikun"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1428760", "kanji": [{"text": "町外れ", "tags": []}, {"text": "街外れ", "tags": []}, {"text": "町はずれ", "tags": ["sK"]}, {"text": "街はずれ", "tags": ["sK"]}], "kana": [{"text": "まちはずれ", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1477840", "kanji": [{"text": "発表", "tags": []}], "kana": [{"text": "はっぴょう", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1516750", "kanji": [{"text": "放送", "tags": []}], "kana": [{"text": "ほうそう", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1549360", "kanji": [{"text": "欄外", "tags": []}], "kana": [{"text": "らんがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1556410", "kanji": [{"text": "例外", "tags": []}], "kana": [{"text": "れいがい", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "1577200", "kanji": [{"text": "可愛い", "tags": ["ateji"]}], "kana": [{"text": "かわいい", "tags": [], "appliesToKanji": ["*"]}, {"text": "カワイイ", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "カワイい", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "かわいーい", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "かわーい", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "かわえー", "tags": ["sk"], "appliesToKanji": ["*"]}, {"text": "カワいい", "tags": ["sk"], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1577440", "kanji": [{"text": "外側", "tags": []}, {"text": "外がわ", "tags": ["sK"]}], "kana": [{"text": "そとがわ", "tags": [], "appliesToKanji": ["*"]}, {"text": "がいそく", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "antonym": [["内側"]]}]},
    {"id": "1589500", "kanji": [{"text": "降りる", "tags": []}, {"text": "下りる", "tags": []}], "kana": [{"text": "おりる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["下り物"]]}]},
    {"id": "1593070", "kanji": [{"text": "越える", "tags": []}, {"text": "超える", "tags": []}], "kana": [{"text": "こえる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1596420", "kanji": [{"text": "早々", "tags": []}, {"text": "早早", "tags": []}], "kana": [{"text": "そうそう", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1598550", "kanji": [{"text": "出かける", "tags": []}, {"text": "出掛ける", "tags": []}], "kana": [{"text": "でかける", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}]},
    {"id": "1603930", "kanji": [{"text": "混じる", "tags": []}, {"text": "交じる", "tags": []}, {"text": "雑じる", "tags": ["rK"]}, {"text": "交る", "tags": ["sK"]}, {"text": "混る", "tags": ["sK"]}], "kana": [{"text": "まじる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"], "related": [["混じる", "こんじる"]]}, {"appliesToKanji": ["*"]}]},
    {"id": "2149890", "kanji": [{"text": "人", "tags": []}], "kana": [{"text": "にん", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "2659710", "kanji": [{"text": "早々", "tags": []}, {"text": "早早", "tags": []}], "kana": [{"text": "はやばや", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}]},
    {"id": "2864572", "kanji": [{"text": "挙がる", "tags": []}, {"text": "挙る", "tags": ["sK"]}], "kana": [{"text": "あがる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["上がる", 23]]}]},
    {"id": "2864818", "kanji": [{"text": "挙げる", "tags": []}], "kana": [{"text": "あげる", "tags": [], "appliesToKanji": ["*"]}], "sense": [{"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"]}, {"appliesToKanji": ["*"], "related": [["手を挙げる", 1]]}, {"appliesToKanji": ["*"], "related": [["声を上げる", 1]]}, {"appliesToKanji": ["*"]}]},
]


JMDICT_GLOSSES = {
    "1352570": [{"gloss": ["to ascend", "to go up", "to climb"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to ascend (as a natural process, e.g. the Sun)", "to rise"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to go to (the capital)"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to be promoted"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to add up to"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to advance (in price)"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to swim up (a river)", "to sail up"], "partOfSpeech": ["v5r", "vi"]}, {"gloss": ["to come up (on the agenda)"], "partOfSpeech": ["v5r", "vi"]}],
    "1404975": [{"gloss": ["fast", "quick", "rapid", "swift", "speedy", "brisk", "prompt"], "partOfSpeech": ["adj-i"]}, {"gloss": ["early", "soon", "earlier than usual"], "partOfSpeech": ["adj-i"]}, {"gloss": ["premature", "too soon", "too early"], "partOfSpeech": ["adj-i"]}, {"gloss": ["easy", "simple", "quick", "fast"], "partOfSpeech": ["adj-i"]}, {"gloss": ["as soon as ...", "the moment ...", "the instant ..."], "partOfSpeech": ["adj-i"]}],
    "1516750": [{"gloss": ["broadcasting", "broadcast", "program", "announcement"], "partOfSpeech": ["n", "vs", "vt"]}],
    "1414170": [{"gloss": ["adult", "grown-up"], "partOfSpeech": ["n", "adj-no", "adj-na"]}],
}


def jmdict_words():
    """JMDICT_WORDS with JMDICT_GLOSSES in their senses, as jmdict-simplified writes them."""
    words = copy.deepcopy(JMDICT_WORDS)
    for w in words:
        for sense, extra in zip(w["sense"], JMDICT_GLOSSES.get(w["id"], ())):
            sense["gloss"] = [{"lang": "eng", "gender": None, "type": None, "text": g}
                              for g in extra["gloss"]]
            sense["partOfSpeech"] = extra["partOfSpeech"]
    return words


def _record(key, name, content, licence):
    digest = hashlib.sha256(store.canonical_json(content).encode()).hexdigest()
    return {"key": key, "name": name, "version": "fixture", "sha256": digest,
            "licence": licence, "licence_checked": "2026-09-24", "redistributable": True,
            "path": "tests/fixture_sources.py"}


def records():
    kanjium, yencken = "CC BY-SA 4.0 (Kanjium)", "CC BY 3.0 (Yencken's dataset)"
    return [
        _record("jmdict", "JMdict excerpt for the fixture's words", jmdict_words(),
                "CC BY-SA 4.0 (EDRDG licence)"),
        _record("jmdict_furigana", "JmdictFurigana excerpt for the fixture's words", FURIGANA,
                "CC BY-SA, the same as JMdict"),
        _record("wiktionary", "Wiktionary stand-in, written for kanji-terrain's tests",
                WIKTIONARY_SNAPSHOT, "ours: written for these tests"),
        _record("kanjidic2", "KANJIDIC2 excerpt for the fixture's kanji", fw.KANJIDIC2,
                "CC BY-SA 4.0 (EDRDG licence)"),
        _record("wordnet", "Japanese WordNet excerpt for the fixture's words", fw.WORDNET_LMF,
                "the Japanese WordNet licence (NICT)"),
        _record("kanjium_lookalikes", "Kanjium lookalikes.txt excerpt", fw.KANJIUM_LOOKALIKES,
                kanjium),
        _record("kanjium_synonyms", "Kanjium synonyms.txt excerpt", fw.KANJIUM_SYNONYMS,
                kanjium),
        _record("kanjium_antonyms", "Kanjium antonyms.txt excerpt", fw.KANJIUM_ANTONYMS,
                kanjium),
        _record("kanjium_kanjidict", "Kanjium kanjidict.txt excerpt, first four columns",
                fw.KANJIUM_KANJIDICT, kanjium),
        _record("kanjium_phonetics", "Kanjium phonetics.txt excerpt", fw.KANJIUM_PHONETICS,
                kanjium),
        _record("yencken_stroke_edit", "Yencken's stroke edit set, excerpt",
                fw.YENCKEN_STROKE_EDIT, yencken),
        _record("yencken_yeh_li", "Yencken's Yeh and Li set, excerpt", fw.YENCKEN_YEH_LI,
                yencken),
        _record("yencken_flashcards", "White Rabbit flashcard pairs (Yencken), excerpt",
                fw.YENCKEN_FLASHCARDS, yencken),
        _record("kanjidist_transport", "kanjidist transport lists, excerpt", fw.KANJIDIST,
                "CC BY-SA 3.0 (computed from KanjiVG); code MIT"),
        fixture_embeddings.record(embeddings()),
        _record("kanjivg", "KanjiVG excerpt: the trees of the fixture's kanji, no drawing",
                fixture_kanjivg.XML, "CC BY-SA 3.0 (KanjiVG, Ulrich Apel)"),
    ]


@functools.lru_cache(maxsize=1)
def kanjivg():
    return layout.parse(fixture_kanjivg.XML.encode("utf-8"))


@functools.lru_cache(maxsize=1)
def atlas():
    """The stand-in atlas (tests/fixture_atlas.py) over every fixture subject."""
    return fixture_atlas.atlas_of(fixture_subjects.everything())


@functools.lru_cache(maxsize=1)
def embeddings():
    """The stand-in meaning vectors for every fixture subject's meanings."""
    return fixture_embeddings.embeddings(fixture_subjects.everything())


def wider_sources():
    """wider.Sources from the excerpts, parsed as the build parses the real files."""
    lexicon = jmdict.Lexicon(jmdict_words())
    return wider.Sources(
        jmdict=lexicon,
        wordnet=wordnet.parse(fw.WORDNET_LMF.encode("utf-8")),
        kanjidic2=kanji_sources.kanjidic2(fw.KANJIDIC2),
        kanjium_lookalikes=kanji_sources.kanjium_groups(fw.KANJIUM_LOOKALIKES),
        kanjium_synonyms=kanji_sources.kanjium_groups(fw.KANJIUM_SYNONYMS),
        kanjium_antonyms=kanji_sources.kanjium_groups(fw.KANJIUM_ANTONYMS),
        kanjium_phonetic_of=kanji_sources.kanjium_phonetic_of(fw.KANJIUM_KANJIDICT),
        kanjium_phonetics=kanji_sources.kanjium_phonetics(fw.KANJIUM_PHONETICS),
        yencken_stroke_edit=kanji_sources.nearest(fw.YENCKEN_STROKE_EDIT),
        yencken_yeh_li=kanji_sources.nearest(fw.YENCKEN_YEH_LI),
        yencken_flashcards=kanji_sources.flashcards(fw.YENCKEN_FLASHCARDS),
        kanjidist_transport=kanji_sources.kanjidist(store.canonical_json(fw.KANJIDIST)),
    )


def inputs(curated=None, parts=None):
    """build.Inputs for tests: the real reviewed lists unless `curated` (transitivity) or
    `parts` (look-alike parts) is given."""
    pairs = build.load_curated()["pairs"] if curated is None else curated
    parts = build.load_curated_parts() if parts is None else parts
    cut = atlas()
    return build.Inputs(curated=pairs, wiktionary=WIKTIONARY_PAIRS,
                        furigana=alignment.furigana_index(FURIGANA),
                        jmdict_tags=alignment.jmdict_tag_index(JMDICT_WORDS),
                        records=[build.curated_record(pairs),
                                 build.curated_parts_record(parts)] + records()
                        + [fixture_atlas.record(cut)],
                        wider=wider_sources(), embeddings=embeddings(), kanjivg=kanjivg(),
                        look_alike_parts=parts, atlas=cut,
                        kanjivg_strokes=fixture_kanjivg_strokes.strokes())
