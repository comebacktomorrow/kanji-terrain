# The terrain file: format 1

The contract between this build and its consumers: the sink, the tsurukame fork (candidate
rung 2) and Sumi. It plays the part the export format plays between the fork and the sink.
`fixtures/terrain-format-fixture.sql` is a small file in exactly this format, for consumers'
tests (below).

A terrain file describes how WaniKani subjects relate to each other. It holds nothing about
any learner. **It is private** (SOURCES.md): it derives from WaniKani's data, which may not be
redistributed.

## The file

- **One SQLite file per build**, `terrain-v<format>-<digest>.sqlite`, for example
  `terrain-v1-c5c9087a9174.sqlite`. The digest is the first 12 hex digits of a sha256 over the
  format version, the builder's source code and each source's content hash. **The name
  therefore changes whenever any input changes, and only then.**
- **`PRAGMA user_version`** is the format version (1). **`PRAGMA application_id`** is
  `0x4B54524E` ("KTRN").
- **Deterministic.** The same inputs give the same bytes from the same SQLite library, and the
  same `python3 -m terrain dump` output from any library.
- **Read-only.** Consumers open it read-only and never write to it.
- Beside it, `terrain-v<format>-<digest>.manifest.json` describes the build (below).

## Compatibility

The format version changes when something a consumer relies on changes meaning or goes away:
a table, a column, a relation type, a dimension, or an evidence key. **Readers must ignore what
they do not know**: new tables, new relation types, new dimensions, new evidence keys, new
meta keys. So T2 added its two tables, T3 its eight relation types and one table, T3a its
three tables, a relation type, a dimension and three evidence keys on `shared_kanji`, T4a
its three tables and a relation type, T4a.1 four evidence keys (tolerant coverage flags on
`shared_meaning` and `twin`, acceptance flags on `close_meaning`), T5 two meta keys
(`wanikani_updated_after`, `wanikani_levels_granted`), and T5.1 four new values of
`part_of_speech` (below), T6 three tables and two relation types, T6.1 one table (`stroke`), T7 five tables and a
meta key (`atlas_version`), and D31 one relation type (`sounds_alike`), without breaking an earlier reader: the format is still 1. (An `anticipated_confusion`'s `also` can now name
`close_meaning` too: it lists every other type between the pair, and a reader filters it by the
types it knows.) Check `user_version` on open, then filter relations by the types you
understand.

## Tables

### `meta (key, value)`

| key | value |
|---|---|
| `format_version` | `1` |
| `version` | the build's version, the same as in the file name (`v1-c5c9087a9174`) |
| `phases` | JSON array of the phases built: `["T1", "T2", "T3", "T3a", "T4a", "T4a.1", "T5", "T6", "T7"]` |
| `builder_version`, `builder_sha256` | the builder's version for people, and the hash of its source |
| `meaning_rule` | how meanings are compared: `tsurukame-answerchecker-meaning-v1` (below) |
| `relation_types` | JSON: each relation type with its dimension and whether it is directed |
| `notice` | starts `PRIVATE.` in a real build, `FORMAT FIXTURE` in the fixture |
| `wanikani_updated_after` | T5. WaniKani's watermark for the subjects the build read: ask WaniKani's API for subjects `updated_after` it to learn what has changed since this file (the sink's token page does). From the API, the newest `data_updated_at` of any subject fetched; from the fork's cache, its `sync.subjects_updated_after`. Absent when a cache has no `sync` table. **Not part of the version** (below) |
| `atlas_version` | T7: the atlas the file carries (`atlas-1e57d760d12d` since T7.2), also the `atlas` source's version. Absent when the build had none (the atlas tables are then empty) |
| `wanikani_levels_granted` | T5, API builds only: the account's subscription line, `3` or `60` (`subscription.max_level_granted`; a subscription of type `unknown` counts as `3`). Only subjects at or below it are in the file, so a relation never has an end above it. Absent from a cache build, which does not read the account. **Not part of the version** |

The version names what the build read of WaniKani, the subjects as decoded, never where they
came from or when. So a refresh that changes nothing the build reads gives the same version
again, and two files of one version can differ in exactly three values: these two meta keys
and the `wanikani` source row's `name`, which says which input was read.

**The input is WaniKani's API** (T5.1). The fork's cache is a deprecated input: it cannot hold
the parts of speech the fork drops (below), so a cache build and an API build of the same day
read different subjects and have different versions.

### `source (key, name, version, sha256, licence, licence_checked, redistributable)`

One row per source the build read. `relation.sources` names sources by `key`.

| key | what | `sha256` is of |
|---|---|---|
| `wanikani` | WaniKani's subjects: `name` says whether from WaniKani's API (`...from WaniKani's API`, T5, the input) or from the fork's cache (`...from the tsurukame cache's subjects table`, deprecated) | every subject as decoded. A review sync or a reworded mnemonic changes nothing; anything the build reads does |
| `curated` | this repository's `curated/transitivity.json` | the list's entries |
| `jmdict` | JMdict, as jmdict-simplified's JSON: irregular-reading tags (T2) | the pinned file |
| `jmdict_furigana` | JmdictFurigana's JSON: which kana belong to which kanji (T2) | the pinned file |
| `wiktionary` | English Wiktionary's Japanese entries that use `{{ja-vp}}`, pinned by revision | the snapshot file of those revisions |
| `kanjidic2` | KANJIDIC2, as jmdict-simplified's JSON: the kanji facts (T3) | the pinned file |
| `wordnet` | Japanese WordNet 2.0, WN-LMF (T3) | the pinned file |
| `kanjium_lookalikes`, `kanjium_synonyms`, `kanjium_antonyms`, `kanjium_kanjidict`, `kanjium_phonetics` | five of Kanjium's files, one source each (T3) | each pinned file |
| `yencken_stroke_edit`, `yencken_yeh_li`, `yencken_flashcards` | three files of Yencken's kanji confusion dataset (T3) | each pinned file |
| `kanjidist_transport` | kanjidist's lists of each jōyō kanji's nearest by optimal transport (T3) | the pinned file |
| `kanjivg` | KanjiVG: each kanji's tree of elements, their positions and strokes (T6) | the pinned file |
| `curated_parts` | this repository's `curated/look_alike_parts.json`: look-alike parts (T6) | the list's entries |

The key of a T3 source names one file, so that `sources` and `found_by` say exactly which list
or measure found a relation.

`licence_checked` is a date, `unchecked`, or `not applicable` for this repository's own list.
`redistributable` is 0 or 1.

### `subject (id, type, level, characters, component_of_count)`

Every WaniKani subject the build saw, whether or not it has relations. A subject that is
missing was not in the cache, as opposed to having no neighbours.

| column | |
|---|---|
| `id` | WaniKani `subject_id`, the key every part of the project joins on |
| `type` | `radical`, `kanji`, `vocabulary` or `kana_vocabulary` (vocabulary with no readings) |
| `level` | WaniKani level |
| `characters` | NULL for a radical that exists only as an image |
| `component_of_count` | **hub count**: how many subjects list this one as a component. 人 is in 95 words; 口 is in 131 kanji |

### `relation (a, b, type, dimension, directed, evidence, sources)`

| column | |
|---|---|
| `a`, `b` | WaniKani subject ids, **always**. Never anything else (*Coming later*, below) |
| `type` | what the relation is (the table below) |
| `dimension` | the kind of relatedness: fixed by the type |
| `directed` | 1: it runs from `a` to `b`, as the type defines. 0: symmetric, **stored once, with `a < b`** |
| `evidence` | a JSON object: what was found (the keys per type are below) |
| `sources` | a sorted JSON array of `source.key`s: always `wanikani`, whose subjects every relation joins, and every other source that found it: `curated` and `wiktionary` for a transitivity pair, the T3 sources for T3's types |

The primary key is `(type, a, b)`, and it is stable from build to build, so it is also how two
builds are diffed. Indexes cover `(a, type)` and `(b, type)`.

**There is no score of the terrain's own**: no strength, weight or confidence, in any column
or evidence key, and nothing that combines relations, sources or dimensions. Two different
relations between the same pair are two rows. Weighing them is the consumer's job, and a
single blended number is what BRIEF.md §3 forbids. Where a source publishes a measurement (the
visual measures of T3's `shape_neighbour`), it is kept as the source gives it, under that
source's key and beside its rank: evidence of what the source said, never a score of the
terrain's.

### View `neighbour (subject, other, type, dimension, direction, evidence, sources)`

Each relation seen from both of its ends: `direction` is `both` for a symmetric relation, `to`
from `a` and `from` from `b` for a directed one. "Everything about 未":

```sql
SELECT other, type, direction, evidence FROM neighbour WHERE subject = 20760;
```

The `a` and `b` inside `evidence` still mean the relation's own `a` and `b`, not
`subject`/`other`.

## Relation types (phase T1)

Every T1 relation comes from WaniKani's own subject data.

| type | dimension | directed | between | in words |
|---|---|---|---|---|
| `has_component` | component | a → b | kanji → radical, word → kanji | b is one of a's components |
| `shared_component` | component | — | kanji, kanji | they have a component in common (未, 末 share 20310) |
| `shared_kanji` | word_family | — | word, word | they contain the same kanji |
| `transitivity_pair` | word_family | — | word, word | same kanji and stem; one transitive, one intransitive (交ぜる, 交じる) |
| `visually_similar` | visual | — | kanji, kanji | WaniKani lists them as looking alike |
| `shared_reading` | phonological | — | any two | they have a reading in common (homophones included) |
| `shared_meaning` | answer_list | — | any two | they accept the same English answer |
| `anticipated_confusion` | answer_list | a → b | any two | a blacklists a meaning that b accepts |

**`answer_list`** is the dimension of the two relations that live in WaniKani's English answer
lists. Those lists say *that* two items compete on the meaning axis, never *why*. The why comes
from the pair's other relations: an `anticipated_confusion` lists them in `also`. BRIEF.md
called its dimension "whatever the pair also is". One column cannot hold several dimensions,
and four in five of these pairs have no other relation at all, so the dimension says where the
relation lives and `also` says what else holds.

What each type can explain, in TAXONOMY.md's terms:

| type | axis it bears on | classes |
|---|---|---|
| `has_component` | both | M5 (the kanji's meaning for a word) and its reverse C#13; M6 (a radical's name); P5 |
| `shared_component`, `visually_similar` | the stimulus: both axes, and production | P2; X1 (misidentified, both axes point at the neighbour) |
| `shared_kanji` | both | P3 |
| `transitivity_pair` | meaning, mostly | M2, T3 |
| `shared_reading` | reading; strongly in production | R15, R16 |
| `shared_meaning` | meaning | M1, and the observability correction of TAXONOMY §3 |
| `anticipated_confusion` | meaning | M1, M2, M3, and the same correction |

Which dimension predicts a confusion depends on the axis and on the task direction
(recognition in WaniKani, production in Sumi): the semantic doc's §32.3. The file records the
relations. It does not decide what they predict.

## Evidence, type by type

All examples are rows of the format fixture. `group_size` is the hub count throughout: how
many subjects share the thing the pair shares. **Hubs are recorded, never capped:** all 4,465
pairs of 人's 95 words are present, each saying 95.

### `has_component`: a has b as a component

```json
{"component_of_count": 3, "position": 0}
```

`position` is b's index in a's component list, which for a word is the kanji's order in the
word (true of all 4,736 multi-kanji words). `component_of_count` is b's hub count.

The graph comes from each subject's own `component_subject_ids`. WaniKani's amalgamation lists
are meant to be the inverse, but go stale when a subject is re-decomposed: 26 subjects
disagree in the 2026-09-24 cache. They are compared, listed in the manifest's notes, and never
used.

A word written with exactly one kanji, such as 得 the word with 得 the kanji, is a
`has_component` pair whose `characters` match.

### `shared_component` and `shared_kanji`

```json
{"via": [{"group_size": 2, "subject": 20310}]}
```

One entry per shared component (for `shared_kanji`, the component is the kanji), by id.
`group_size` counts the kanji having that component (`shared_component`), or the words having
that kanji (`shared_kanji`). T3a adds to each of `shared_kanji`'s entries how the two words read
that kanji (below, "What the first consumer asked for").

### `transitivity_pair`

```json
{"a": {"okurigana": "げる", "readings": ["あげる"], "valency": ["transitive"]},
 "b": {"okurigana": "がる", "readings": ["あがる"], "valency": ["intransitive"]},
 "found_by": ["shared_stem", "wiktionary"], "intransitive": 2491, "kanji_part": "上",
 "productive_form": null, "stems": ["あ"], "transitive": 2490,
 "wiktionary": [{"page": "あげる", "revid": 102}]}
```

Two words that differ in valency. `found_by` names everything that says so, and `sources`
follows from it:

| `found_by` | means | pairs (2026-09-24) |
|---|---|---|
| `shared_stem` | the same characters up to the trailing hiragana (`kanji_part`), readings that share a stem once that hiragana is taken off (`stems`), and one word tagged transitive and the other intransitive by WaniKani | 181 |
| `curated` | listed in `curated/transitivity.json`: pairs whose kanji reading changes between the two words | 3 |
| `wiktionary` | English Wiktionary's `{{ja-vp}}` names the two words; `wiktionary` lists the pages and revisions | 145 |

Combined: 138 pairs are found by both the stem rule and Wiktionary, 43 by the rule alone,
2 by the list and Wiktionary (出す/出る, 消す/消える), 1 by the list alone (入れる/入る), and 5 by
Wiktionary alone. Wiktionary never reverses the roles the other two assign. For 入る it pairs
入れる with the older reading いる, not はいる, so that pair stays the list's.

- **Why a list and Wiktionary at all.** The stem is what keeps 下げる (さ-) apart from 下りる
  (お-) and 下る (くだ-). But for 出す/出る each stem is a kun reading of 出, exactly as with
  下げる/下りる, so no rule over readings can separate the real pairs from the false ones.
  Loosening the rule adds four wrong pairs (行く/行う, 覆う/覆る...) for two right ones.
- **Roles.** `transitive` and `intransitive` come from whoever found the pair: WaniKani's tags
  for the stem rule, and the list or `{{ja-vp}}` otherwise. `valency` always shows WaniKani's
  own tags, so a disagreement stays visible: WaniKani tags both 越す and 越える transitive,
  and only Wiktionary pairs them. The roles are null only if the sources that found a pair
  disagree (never, today), or if the stem rule alone found it between two words that both
  carry both tags (none do).
- **`kanji_part`** is null for a pair across different kanji. Three of the five pairs only
  Wiktionary names are like that: 表す/現れる, 使う/仕える and 致す/至る.
- **`stems`** is empty unless the stem rule found the pair. Each side's `readings` are then the
  readings that gave the stems, and otherwise all of the word's readings.
- **`productive_form`** is set when one word is the other's regular passive or causative, as
  the grammar forms them: 呼ぶ/呼ばれる, 待つ/待たせる, 合う/合わせる, 生む/生まれる. It gives
  that word's `subject` and its `form` (`passive`, `causative`). Such a pair differs in voice
  rather than being two verbs, even where the form has become a word of its own (生まれる). It
  is kept, and marked: 8 pairs, all found by the stem rule alone. 見せる is not 見る's
  causative (見させる), so 見る/見せる is not marked.

The builder checks every pair on the list against WaniKani's data: one it no longer bears out is
left out and named in the manifest's notes. The notes also list the candidates the stem rule
turned down that nothing else found (34), and the `{{ja-vp}}` pairs that name a word WaniKani
does not teach.

### `visually_similar`

```json
{"listed_by": [{"position": 0, "subject": 20760}, {"position": 0, "subject": 20770}]}
```

Who lists whom, and where in their list. WaniKani's lists are reciprocal but for one pair
(良 lists 郎), so a relation with one `listed_by` entry is that one-way listing. Only
WaniKani's `visually_similar_kanji_ids` are used. The fork's visually-similar *string* is not
WaniKani's and is never read (SOURCES.md).

### `shared_reading`

```json
{"via": [{"a": [{"primary": true, "type": null}],
          "b": [{"primary": true, "type": null}],
          "group_size": 2, "reading": "あげる"}]}
```

One entry per shared reading, in hiragana (katakana is read as hiragana, as the checker does).
`a` and `b` say how each side has it: `type` is `onyomi`, `kunyomi`, `nanori` or null (WaniKani
types kanji readings only), and `primary` is WaniKani's flag. The checker accepts only a
kanji's primary reading, and every reading of a word. Kana vocabulary has no readings in
WaniKani's data and takes no part. こう is shared by 71 subjects.

### `shared_meaning`

```json
{"a_accepts_all_of_b": true, "a_accepts_all_of_b_within_tolerance": true,
 "b_accepts_all_of_a": false, "b_accepts_all_of_a_within_tolerance": false,
 "via": [{"a": [{"text": "To Go Down", "type": "primary"}],
          "b": [{"text": "To Go Down", "type": "secondary"}],
          "group_size": 3, "meaning": "to go down"}, ...]}
```

One entry per shared accepted meaning, keyed by the checker's normalized form, with each side's
original text and type (`primary`, `secondary`, `auxiliary_whitelist`). The coverage flags come
in two kinds ("Meaning comparisons" has the rules):

- `a_accepts_all_of_b` compares the lists **exactly**: every accepted meaning of b, normalized,
  is also one of a's. Rounds 1 and 2 of terrain-fit used these, and they stay as they were.
- `a_accepts_all_of_b_within_tolerance` asks **the device's check**: would a mark every accepted
  meaning of b right, near misses included? It is what the device does with WaniKani's lists.

Where either holds, **a confusion of a with b can never be seen on the meaning axis**: whatever
right answer for b the learner gives, a takes it. 下りる accepts all of 下る's meanings; the
reverse fails only on 下りる's extra meanings. The tolerant flag holds wherever the exact one
does, and sometimes where it does not: radical 門 takes "Gate", kanji 門 also "Gates", which the
radical takes as a near miss. On 2026-09-25, 602 of the 38,596 flags (19,298 pairs, two each)
are false exactly and true within tolerance, the count terrain-fit's round 3 found with its own
reproduction of the checker.

### `anticipated_confusion`: a blacklists a meaning that b accepts

```json
{"also": ["shared_kanji", "transitivity_pair"],
 "entries": [{"accepted_as": [{"text": "To Raise", "type": "auxiliary_whitelist"}],
              "blacklisted": "To Raise", "group_size": 2,
              "within_typo_tolerance_of": ["To Rise"]}],
 "reciprocal": false}
```

WaniKani marks b's answer wrong on a on purpose, so on a's meaning axis the slip toward b is
caught.

- `entries`: one per blacklisted meaning of a that b accepts. `group_size` counts the subjects
  that accept it.
- `within_typo_tolerance_of`: a's own meanings that the checker would otherwise have accepted
  the blacklisted text as a typo of. **Many blacklist entries exist for that reason alone**
  (亅 "Barb" blacklists "Bark", which makes 樹皮 and 鳴き声 targets). Some are both: 挙がる's
  "To Raise" is one edit from its own "To Rise", and is also 挙げる's meaning. In the
  2026-09-24 cache, 889 of the 1,065 entries that name another subject carry this flag.
- `reciprocal`: b also blacklists one of a's meanings (上げる and 下げる).
- `also`: every other relation type between a and b, in either direction. Empty for four
  pairs in five.

## Reading alignment (phase T2)

Which kana of each WaniKani word belong to which kanji, which of the kanji's readings they are,
what changed at the boundary, and whether the reading is irregular. WaniKani does not provide
this. It serves TAXONOMY.md's reading classes R4 (rendaku), R5 (sound change at a boundary),
R10 (another reading of the same type) and R12 (an irregular word read kanji by kanji), and it
gives a word's readings an on/kun type through their kanji.

### `word_reading (subject, reading, aligned, method, irregular, jmdict, sources)`

One row per reading of every WaniKani vocabulary item (6,925 on 2026-09-24), aligned or not.
**A reading that could not be aligned is here with `aligned = 0` and no segments. It is never
split by guesswork** (83 today: counted numbers such as 二台 and 四十二, and readings JMdict
files under another spelling, such as 良い read いい).

| column | |
|---|---|
| `reading` | as WaniKani gives it |
| `method` | how JmdictFurigana matched it: `exact`; `kana_insensitive` (WaniKani spells in hiragana what JMdict spells in katakana, アメリカ人 あめりかじん); `without_affix_marker` (WaniKani's 〜 in 〜人 is not read); `outer_kana_apart` (kana before or after the kanji is its own segment: 放送する is 放送 plus する). NULL when not aligned |
| `irregular` | JSON array, empty when regular: `jukujikun` (JMdict's gikun tag: 大人 おとな, 今日 きょう), `ateji` (JMdict's ateji tag: 可愛い), `kanji_group` (JmdictFurigana keeps several kanji under one reading, so no kanji-by-kanji split exists) |
| `jmdict` | JSON array of the JMdict entry ids the reading matched: provenance, and a way into JMdict |
| `sources` | JSON array: `wanikani`, plus `jmdict_furigana` when aligned and `jmdict` when JMdict knows the word. JMdict knows 21 of the 83 unaligned readings, so their `irregular` can still say `ateji` |

### `alignment (subject, reading, position, characters, kana, kind, kanji, base_reading, reading_type, changes)`

One row per segment of an aligned reading. Its `characters` join to the word's characters
(without 〜), and its `kana` to the reading, in hiragana.

```text
手紙 てがみ   0  手  て    kanji  20500  て    kunyomi  []
              1  紙  がみ  kanji  20800  かみ  kunyomi  ["rendaku"]
学校 がっこう 0  学  がっ  kanji  20650  がく  onyomi   ["sokuon"]
外れる        0  外  はず  kanji  20580  はず  kunyomi  []
              1  れる れる kana
大人 おとな   0  大人 おとな kanji_group
```

| column | |
|---|---|
| `kind` | `kanji` (one kanji), `kanji_group` (several kanji under one reading), `kana` |
| `kanji` | the WaniKani kanji's subject id, for a `kanji` segment WaniKani teaches. 々 is the kanji it repeats: in 早々 はやばや both segments are 早 |
| `base_reading`, `reading_type` | the reading of that kanji, among WaniKani's own, that the kana comes from, and its type (`onyomi`, `kunyomi`, `nanori`). A plain listed reading wins over a changed one: 大臣's 大 is だい, not たい voiced |
| `changes` | JSON array of what changed from `base_reading`: `rendaku` (the first mora voiced; ち and つ also as じ and ず, 世界中 せかいじゅう), `handakuten` (h- to p-), `sokuon` (the last mora a small っ, がく to がっ, or one added after a one-mora reading, み to みっ). `[]` when the kana is the reading itself. NULL when none of WaniKani's readings of the kanji explains the kana (80 segments, 0.7%, e.g. 文字's 文 read も), for the 2 kanji WaniKani does not teach, and for `kana` and `kanji_group` segments |

On 2026-09-24: 14,105 segments, of which 11,978 are single kanji; 279 show rendaku, 226 sokuon
and 84 handakuten.

- **Rendaku proper is a later element's voicing.** A voiced first segment is rare: the two
  there are, 〜狩り and 〜漬け, are suffixes that WaniKani marks with 〜.
- **The explanation is relative to WaniKani's readings.** A reading WaniKani does not list
  leaves `changes` NULL rather than being forced into a sound change. KANJIDIC2's lists were
  measured and not used: it lists many changed forms as readings of their own (玉 as -だま,
  火 as -び), which would hide rendaku that is really there.

## Relations from wider sources (phase T3)

T3 reads dictionaries and kanji datasets beyond WaniKani (SOURCES.md has their terms): JMdict's
entries and cross-references, Japanese WordNet, Kanjium's curated lists, Yencken's similarity
sets, kanjidist's shape distances and KANJIDIC2. **Every relation still joins two WaniKani
subjects.** A kanji is matched by its characters, a word by its characters and a reading.
What a source says about something WaniKani does not teach is counted in the manifest's notes
(`*_outside_wanikani`) and left out.

| type | dimension | directed | between | in words | found by |
|---|---|---|---|---|---|
| `same_word` | lexical | — | word, word | a dictionary files them as one word spelled two ways, read the same (上る, 登る) | `jmdict`, `wordnet` |
| `alternative_kanji` | lexical | — | kanji, kanji | the kanji two such spellings swap (上, 登 at のぼ) | as their `same_word`, with `jmdict_furigana` |
| `see_also` | lexical | — | word, word | JMdict cross-references one to the other (直す, 治す) | `jmdict` |
| `part_of_speech_pair` | word_family | a → b | word, word | b is a with an ending that makes it another part of speech (決定, 決定する) | `wanikani` |
| `antonym` | semantic | — | kanji, kanji; word, word | opposite meanings (上, 下; 上げる, 下げる) | `kanjium_antonyms`, `jmdict`, `wordnet` |
| `near_synonym` | semantic | — | kanji, kanji; word, word | similar meanings (早, 速), or a sense in common (天気, 天候) | `kanjium_synonyms`, `wordnet` |
| `shape_neighbour` | visual | — | kanji, kanji | a source places them near in shape (派, 旅) | `kanjium_lookalikes`, `yencken_flashcards`, `yencken_stroke_edit`, `yencken_yeh_li`, `kanjidist_transport` |
| `phonetic_series` | phonological | — | kanji, kanji | the same phonetic component (清, 晴, 精 and 静 all have 青) | `kanjium_kanjidict`, `kanjium_phonetics` |

**A type is a mechanism, and its sources are who says so.** Where more than one source can say
it (`same_word`, `antonym`, `near_synonym`, `shape_neighbour`), the evidence has `found_by`, the
sources that did, and keeps each one's details under that source's key, as `transitivity_pair`
does. `sources` names them too. So precision per source stays measurable on the candidate
ladder: count by `found_by`.

On 2026-09-24:

| type | rows | found by |
|---|---|---|
| `same_word` | 117 | JMdict and WordNet 83, JMdict alone 22, WordNet alone 12 |
| `alternative_kanji` | 91 | |
| `see_also` | 188 | |
| `part_of_speech_pair` | 92 | する 82, に 9, の 1 |
| `antonym` | 1,713 | WordNet 1,311, Kanjium 380, JMdict 51 |
| `near_synonym` | 9,282 | WordNet 8,856, Kanjium 426 |
| `shape_neighbour` | 39,440 | kanjidist 24,939, Yeh and Li 12,897, stroke edit 12,863, White Rabbit 428, Kanjium 290 |
| `phonetic_series` | 1,398 | |

What each can explain, in TAXONOMY.md's terms:

| type | axis it bears on | classes |
|---|---|---|
| `same_word`, `alternative_kanji` | meaning, where WaniKani often accepts either word's answer (`shared_meaning`'s coverage flags say when), and production: which kanji the word is written with | M1; in production, the other spelling's kanji |
| `see_also` | meaning, mostly | M1, P2 |
| `part_of_speech_pair` | meaning | M4 |
| `antonym` | meaning | M3 |
| `near_synonym` | meaning, and production | M1, M9 |
| `shape_neighbour` | the stimulus: both axes, and production | P2, X1; R15 and R16 through the neighbour's reading (派 answered たば, from 旅) |
| `phonetic_series` | reading, and production | R15, R16 |

T3 explains more of WaniKani's own anticipated confusions: 660 of the 2,605 now have another
relation in `also`, against 546 with T1 alone (antonym 109, near_synonym 69, shape_neighbour
31, see_also 24). Most of the rest are the typo guards `within_typo_tolerance_of` marks.

### `same_word`

```json
{"found_by": ["jmdict", "wordnet"], "jmdict": {"entries": ["1404975"]},
 "readings": [{"reading": "はやい", "swaps": [{"a": {"characters": "早", "kanji": 20600},
                                             "b": {"characters": "速", "kanji": 20910},
                                             "kana": "はや"}]}],
 "wordnet": {"entries": ["wnja-a-1148"]}}
```

- **JMdict** matched both words to one entry through one reading, in T2's lookups. A match by
  `outer_kana_apart` is left out: it matched only the word's kanji part (放送 for 放送する).
- **WordNet** matched both to one wnja entry whose readings include one they share. wnja merges
  homographs, so the entry alone is not enough: 下 (した) and 元 (もと) are in one of its entries
  and are not one word.
- `readings`: each reading the two share, with `swaps`, where their aligned spellings differ,
  segment by segment. `swaps` is null where the two alignments do not correspond (5 pairs, such
  as 一人 and 独り).
- JMdict files apart some words that WordNet files as one: 上げる, 挙げる and 揚げる are three
  JMdict entries and one wnja entry. The 12 pairs WordNet alone finds are of that kind (直す and
  治す, 務める and 勤める).

### `alternative_kanji`

```json
{"via": [{"a": 21900, "b": 22700, "found_by": ["jmdict", "wordnet"], "kana": "はや",
          "reading": "はやい"}]}
```

Each `same_word` pair whose spellings swap these two kanji at the same kana. `a` is the word
with kanji a, `b` the word with kanji b. It is the kanji-level form of `same_word`, and the
precise way to aggregate words up to kanji (the semantic doc's §7): only where the two kanji
fill the same place in the same word.

### `see_also`

```json
{"citations": [{"entry": "1352320", "from": 2490, "sense": 1, "to": 4853,
                "to_entry": "2864818", "to_sense": 9}]}
```

Each cross-reference: whose entry (`from`, `entry`) cites whose (`to`, `to_entry`), in which
sense of the citing entry (numbered from 1), and the sense of the other it names, if it names
one.

- A cross-reference is followed only when exactly one JMdict entry fits it. 70 fit several and
  140 name none (a malformed one reads `ふり・8`); the manifest lists them. 1,120 point at words
  WaniKani does not teach.
- A sense that JMdict restricts to other spellings of an entry is not followed from this one.
- These are JMdict's editorial links. Most join words a learner can confuse (直す and 治す,
  市立 and 私立, 階段 and 段階). Some go through senses a learner will not meet: 味噌 cites 見る
  from its dialect sense "try".

### `part_of_speech_pair`: b is a with an ending

```json
{"a_parts_of_speech": ["noun", "suffix"], "b_parts_of_speech": ["suru_verb", "transitive_verb"],
 "changes": [], "ending": "する"}
```

WaniKani's data alone. The endings are する, に, の, な and と. b's reading must be one of a's
with the ending, which keeps out 行 (ぎょう) and 行く, and 主 (ぬし) and 主に (おもに). Before する,
a's last つ, く or ち may become a small っ, as T2 labels it: 罰 (ばつ) and 罰する (ばっする) have
`changes` `["sokuon"]`. Answering 決定する with "decision" is TAXONOMY's M4.

### `antonym` and `near_synonym`

```json
{"found_by": ["jmdict", "wordnet"],
 "jmdict": {"citations": [{"entry": "1352320", "from": 2490, "sense": 1, "to": 2495,
                           "to_entry": "1184170", "to_sense": 2}]},
 "wordnet": {"a_senses": 20, "b_senses": 10,
             "opposed": [{"a": "wnja-01974062-v", "b": "wnja-01973125-v"}]}}
```

- `kanjium_antonyms`, `kanjium_synonyms`: `listed_by`, the kanji whose line in Kanjium's list
  names the other. These are kanji pairs.
- `jmdict` (antonyms only): `citations`, as in `see_also`, from JMdict's `antonym` field.
- `wordnet`: for `near_synonym`, `shared`, each synset both words have, with its Interlingual
  Index id (`ili`) and `group_size`, the WaniKani words in it; for `antonym`, `opposed`, each pair
  of synsets WordNet makes opposites (carried over from the Princeton WordNet), a's first.
  `a_senses` and `b_senses` count each word's synsets.
- **WordNet is the noisiest source here.** Its Japanese words were attached to the Princeton
  WordNet's senses largely automatically, and it merges homographs. So a shared synset can be a
  sense WaniKani does not teach (上げる shares "give" with 与える), or a plain error: wnja puts
  大切, which it reads only たいせつ ("important"), in the synset for the final part of
  something, beside 最後. A check by hand of 40 random pairs whose shared synset holds at most
  three WaniKani words found 24 clear synonyms, 13 plausible in some sense and 3 wrong (on
  2026-09-24). Pairs through larger synsets are looser. `group_size` and the sense counts are
  there to filter with.
- Two words WordNet matched to one entry share all of its synsets. They are `same_word`, or
  nothing (a merged homograph), never `near_synonym`: 111 pairs. Nor is a
  `part_of_speech_pair` (4).
- WordNet finds 5,248 of WaniKani's 6,757 words: 5,138 by spelling and reading, 110 as する
  verbs. Kana vocabulary and words with 〜 are not looked up.

### `shape_neighbour`

```json
{"found_by": ["kanjidist_transport", "kanjium_lookalikes", "yencken_stroke_edit",
              "yencken_yeh_li"],
 "kanjidist_transport": {"a_ranks_b": 2, "b_ranks_a": 1, "distance": 0.0273},
 "kanjium_lookalikes": {"listed_by": [656, 657]},
 "yencken_stroke_edit": {"a_ranks_b": 1, "b_ranks_a": 1, "similarity": 1.0},
 "yencken_yeh_li": {"a_ranks_b": 2, "b_ranks_a": 1, "similarity": 0.667}}
```

Two kinds of source:

- **Lists.** `kanjium_lookalikes`, Kanjium's groups of kanji that look alike, and
  `yencken_flashcards`, the similar kanji White Rabbit Press printed on its JLPT 3 flashcards,
  as Yencken recorded them (`cards` are his card numbers). `listed_by`: whose line or card
  names the other.
- **Measures, as each source publishes its nearest.** `yencken_stroke_edit` and `yencken_yeh_li`
  are the 10 nearest of each of the 1,945 jōyō kanji of before 2010, by stroke edit distance
  and by Yeh and Li's radical measure, both given as a `similarity` (Yencken's: for stroke edit,
  1 minus the edits over the strokes). `kanjidist_transport` is each of today's 2,136 jōyō
  kanji's nearest by the Kanjistat optimal-transport `distance`, lower being nearer: between 2
  and 58 of them (25 in the middle), none farther than 0.25. `a_ranks_b` is
  b's rank in a's published list, counted from 1 with equal measurements sharing a rank, or
  null where a's list does not have b.

Read them knowing that:

- **A published list is its source's cut, not a judgement that the pair look alike, and all
  of it is kept.** Far down kanjidist's lists the kanji no longer look alike (避 is 速's 26th, at
  0.1496). Sumi, which reads
  kanjidist too, cuts at a transport distance of 0.12 (3,958 of these 24,939 pairs) and at a
  stroke edit distance of 0.25 by its own normalization. Cut on `distance`, `similarity` or the
  ranks. The terrain does not.
- Yencken's sets cover the jōyō list of before 2010 and kanjidist's today's. 211 of
  WaniKani's 2,102 kanji are missing from Yencken's and 100 from kanjidist's, mostly the kanji
  WaniKani teaches beyond jōyō.
  kanjidist also publishes a stroke edit list and a radical list. They repeat Yencken's two,
  pair for pair, and are not read.
- The measures are symmetric, so one pair has one measurement, whichever side listed it.
- 派 and 旅, the pair of TAXONOMY.md §11a, are here by both of Yencken's measures, and in no
  list of WaniKani's.

### `phonetic_series`

```json
{"group_size": 2, "phonetic": "交", "phonetic_kind": "single_reading",
 "phonetic_readings": ["こう"], "shared_onyomi": ["こう"]}
```

Kanjium's phonetic component of each kanji: the part that carries the sound (清, 晴, 精 and 静
have 青, read せい). `phonetic_readings` are the component's readings in hiragana, and
`phonetic_kind` is Kanjium's category for it: `absolute`, `single_reading` or `mixed_reading`,
which Kanjium names and does not define. `group_size` counts the WaniKani kanji with the
component. `shared_onyomi` is what the two kanji share of WaniKani's on'yomi: empty for 1 in 4
pairs (青 せい, 情 じょう). 1,110 of WaniKani's kanji have a phonetic in Kanjium, and 1,093 of
those have an on'yomi that is one of their component's readings, voiced or not.

### `kanji_info (subject, grade, strokes, frequency, jlpt, radical, phonetic, sources)`

One row per WaniKani kanji (2,102).

| column | |
|---|---|
| `grade` | KANJIDIC2's: 1 to 6 is the school grade of a jōyō kanji, 8 jōyō taught in secondary school, 9 and 10 jinmeiyō (for names); NULL for neither. 2,002 of WaniKani's kanji are jōyō, 78 jinmeiyō |
| `strokes` | KANJIDIC2's stroke count |
| `frequency` | KANJIDIC2's rank among the 2,500 kanji used most in newspapers, NULL beyond them. This is the corpus frequency the semantic doc asks for, at kanji level: for the hubs of its §32.4 |
| `jlpt` | KANJIDIC2's JLPT level, from the old four-level test (4 is the easiest) |
| `radical` | the classical (Kangxi) radical's number |
| `phonetic` | Kanjium's phonetic component, as in `phonetic_series` |
| `sources` | JSON array: `kanjidic2` and `kanjium_kanjidict` where each knew the kanji. Empty for 々, which WaniKani teaches as a kanji and KANJIDIC2 does not list |

Word frequency is not built. jmdict-simplified keeps only JMdict's `common` flag, and the word
lists Kanjium carries come from sources whose terms are unclear (SOURCES.md).

## What the first consumer asked for (phase T3a)

BRIEF.md's T3a: four things the first analysis on the terrain (terrain-fit, whose REPORT.md §9
asked for them) had to derive from the cache itself, and every consumer would. No new source:
all four come from WaniKani's data and T2's alignment. The answer lists are WaniKani's content,
like the relations, and the file stays private for them too.

| type | dimension | directed | between | in words |
|---|---|---|---|---|
| `twin` | identity | — | two subjects of different types | the same characters: radical 口, kanji 口, word 口 |

### The answer lists: `subject_reading`, `subject_meaning`, `part_of_speech`

Every reading and meaning of every subject, as the checker sees them. They serve the sink's X1
detector (practice-sink TAXONOMY.md §4), which asks whether a wrong reading and a wrong meaning
are both exactly another item's.

`subject_reading (subject, position, reading, hiragana, is_primary, reading_type, accepted)`:

| column | |
|---|---|
| `position` | the reading's place in WaniKani's list, from 0. It is the key, with `subject`: a kanji can list one reading twice (死 lists し as on'yomi and as kun'yomi) |
| `reading` | as WaniKani gives it |
| `hiragana` | in hiragana, as the checker compares it |
| `is_primary` | WaniKani's flag |
| `reading_type` | `onyomi`, `kunyomi` or `nanori` for a kanji; NULL for a word |
| `accepted` | 1 when the fork's AnswerChecker accepts it: a kanji's primary readings, and every reading of a word. A kanji's other readings get OtherKanjiReading: the answer shakes, and is marked neither right nor wrong |

`subject_meaning (subject, position, meaning, meaning_type, accepted, normalized)`:

| column | |
|---|---|
| `position` | the meaning's place in WaniKani's list, from 0 |
| `meaning` | as WaniKani gives it |
| `meaning_type` | WaniKani's: `primary`, `secondary`, `auxiliary_whitelist` or `blacklist`, the names T1's evidence already uses |
| `accepted` | 0 for a blacklisted meaning, 1 for every other: the checker takes auxiliary meanings too, though WaniKani does not show them |
| `normalized` | by the `meaning_rule`, so that a consumer compares the way this file did |

The brief named four statuses: primary, accepted, auxiliary and blacklisted. Here they are
WaniKani's four types, with `accepted` as a column of its own, since an auxiliary meaning is
accepted too. And auxiliary meanings are not only the old radical names the brief mentions:
14,428 of the 16,223 are on words, as 上げる takes "To Raise".

`part_of_speech (subject, position, part_of_speech)`: each word's parts of speech in
WaniKani's order, named as WaniKani names them with spaces as underscores, and の, な, い and する
spelled out as the fork spells them (`noun`, `godan_verb`, `na_adjective`, `suru_verb`...).
Every word has at least one.

**The file says what WaniKani says, not what the device knows** (T5.1). WaniKani uses four
parts of speech the fork does not know. The fork's `convertPartOfSpeech` has no case for them
and drops them, so the device never sees them, and a build from the fork's cache never has them:

| `part_of_speech` | words (2026-09-27) | e.g. |
|---|---|---|
| `verbal_noun` | 1,168 | 発表, 除外 (beside `noun`) |
| `independent_noun` | 15 | 命, 罪, 帝 (their only part of speech) |
| `こそあど_word` | 12 | これ, それ, あれ, どれ, この, ここ... |
| `オノマトペ` | 3 | ふわふわ, ペラペラ, ドキドキ |

They are an addition, so the format stays 1: a reader that knows only the fork's twenty names
ignores these rows. Teaching the fork the four is a fork session's job. Until then, a consumer
comparing with what the device shows should leave them out. The manifest's notes list each
word that has one (`part_of_speech_the_fork_does_not_know`). A new name WaniKani adds later
will be kept the same way, spelled as WaniKani spells it.

`subject_reading` is indexed by `hiragana` and `subject_meaning` by `normalized`, for the
lookup X1 makes: which subjects take, or blacklist, what was typed.

```sql
SELECT subject, meaning_type, accepted FROM subject_meaning WHERE normalized = 'to raise';
```

On 2026-09-24: 11,317 readings, 35,785 meanings, 9,382 parts of speech. On 2026-09-27, from the
API: 11,315 readings, 35,792 meanings, 10,580 parts of speech.

### `twin`

```json
{"a_accepts_all_of_b": false, "a_accepts_all_of_b_within_tolerance": false,
 "b_accepts_all_of_a": true, "b_accepts_all_of_a_within_tolerance": true,
 "shared_meanings": ["person"]}
```

Two subjects of different types written with the same characters. WaniKani teaches each as an
item of its own. `shared_meanings` are the accepted meanings both take, normalized, and the
coverage flags are `shared_meaning`'s, exact and within tolerance: where either holds, no answer
that is right for b is ever marked wrong on a. 28 twin flags are false exactly and true within
tolerance (radical 皿 "Plates" and kanji 皿 "Plate"). A consumer can so tell twins apart from the
relations along which items compete. BRIEF.md T3a says why that matters: the first analysis found twins protective
on average, and 得 the exception, whose kanji and word share "gain" and each accept answers the
other does not.

On 2026-09-24: 1,122 twins, 639 kanji and word, 331 radical and kanji, 152 radical and word.
47 share no meaning, most of them radicals WaniKani names for a mnemonic (radical 未 and kanji
未). A word written with one kanji was already a `has_component` pair; `twin` says that the
characters are the same.

### Reading agreement on `shared_kanji`

```json
{"via": [{"a_readings": ["うえ"], "b_readings": ["あ"], "group_size": 4,
          "reading_agreement": "other", "subject": 20440}]}
```

That is 上 (うえ) and 上げる (あげる), which read their shared 上 two ways. For each kanji two
words share, the readings of it each word uses (`a_readings`,
`b_readings`), among WaniKani's readings of that kanji: T2's `base_reading`, so the がみ of 手紙
counts as かみ. `reading_agreement` is `same` when the two share one, `other` when they share
none, and `unknown` when either word has none: it did not align, the kanji is in a
`kanji_group` (大人), or none of WaniKani's readings explains its kana. A word with two readings
can read the kanji two ways, and `same` then means that one of them matches.

On 2026-09-24, over the 73,820 kanji that pairs of words share: 44,008 `same`, 22,773 `other`
and 7,039 `unknown`. A sibling that reads the kanji another way is what raised reading errors in
the first analysis, and one that reads it the same way lowered them; pooled, the two cancel.

## WaniKani's English, by dictionary and by model (phase T4a)

BRIEF.md's T4a, with two additions David agreed on 2026-09-25: the dictionaries' English beside
WaniKani's, and `close_meaning`. They serve the sink's meaning classes (practice-sink
TAXONOMY.md): M7, the right concept in English WaniKani does not take; M9, a near meaning; and
M10, a meaning near nothing. The sink compares a typed answer with these. **Typed answers are
the learner's, and never come here**; the file gives the sink what to compare them with, and
the recipe to embed them the same way.

| type | dimension | directed | between | in words |
|---|---|---|---|---|
| `close_meaning` | answer_list | — | two subjects that share no accepted meaning | the English WaniKani teaches for them is near, by the pinned model: 領 Territory, 域 Region |

`close_meaning` is `answer_list`, beside `shared_meaning`, and not `semantic`: it measures
WaniKani's English labels, which is what a learner who places kanji on English confuses, and
is not a claim about the Japanese (the ML addendum's §28.3: English similarity is the signal for
a WaniKani meaning error, and noise for the question "are these Japanese words related").

### `dictionary_meaning (subject, position, source, entry, sense, lookup, gloss, gloss_type, normalized, sense_tags)`

Each subject's English as KANJIDIC2 or JMdict gives it, whether WaniKani takes it or not.

| column | |
|---|---|
| `position` | from 0, per subject: KANJIDIC2's order, or JMdict's entries by id, then senses, then glosses |
| `source` | `kanjidic2` or `jmdict` |
| `entry`, `sense` | the JMdict entry id and the sense number (from 1); NULL for KANJIDIC2 |
| `lookup` | how the subject was matched: `character` (a kanji, in KANJIDIC2), `word` (T2's lookups found the word itself), `core` (T2 found the word through its kanji alone: 放送する through 放送, so these are 放送's glosses, another part of speech of the same word), `kana` (a word WaniKani writes in kana alone, found by its kana) |
| `gloss` | as the dictionary gives it |
| `gloss_type` | JMdict's: NULL for a plain gloss, or `explanation`, `literal`, `figurative`, `trademark` |
| `normalized` | by the `meaning_rule`, as `subject_meaning.normalized` is |
| `sense_tags` | JSON: the sense's JMdict tags that are present, under `pos`, `misc` (`uk`, `arch`, `col`...), `field` and `dialect`; NULL for KANJIDIC2 |

A JMdict sense restricted to other spellings or readings is left out: 上る, 登る and 昇る share
one entry, and "to be promoted" is 昇る's alone. A kana word takes only unrestricted senses of
the one entry its kana names. Where several have that reading, the build keeps those JMdict
marks common, then of those the ones usually written in kana (`uk`), then the ones written in
kana alone, and notes any word still left with several rather than guessing. The order matters:
JMdict spells its interjections これ ("hey!") and あの ("say") in kana alone, and WaniKani's これ
and あの are 此れ ("this") and 彼の ("that over there"). All 60 of WaniKani's kana words resolve.
Radicals have none: their names are WaniKani's.
Indexed by `normalized`, for the sink's lookup: is what was typed in the dictionary's English
for this item, or for another?

```sql
SELECT subject, gloss FROM dictionary_meaning WHERE normalized = 'roughly';
```

On 2026-09-25: 43,276 rows for 8,865 subjects. 2,101 kanji have 7,797 meanings (KANJIDIC2 has
none for 々); 6,704 of the 6,757 words have 34,329 glosses of their own word and 746 as `core`;
all 60 kana words have 404. The 53 words without any are numbers and counters (二台, 四十二階),
names and places (新宿, 淀川) and set phrases (腹が減った), which JMdict does not list. 14,482 of
the 25,244 distinct normalized glosses are no subject's WaniKani meaning.

### `embedding_model (key, recipe, calibration)` and `meaning_vector (model, text, vector)`

`meaning_vector` holds a vector for every distinct `normalized` meaning in `subject_meaning`,
blacklisted ones too (a typed answer near a blacklisted meaning is one WaniKani anticipated).
A vector belongs to a string, not a subject: "raise" has one vector, whichever subjects take
it. Join on `subject_meaning.normalized = meaning_vector.text`.

- `vector` is little-endian float32, `recipe.dimensions` of them, scaled to unit length, so the
  cosine of two vectors is their dot product.
- `model` names the `embedding_model` row. There is one.
- `recipe` (JSON) is everything that decides the numbers: the model's repository and revision,
  the sha256 of every file it reads, the text put before each string (`prefix`), the pooling,
  the runtime and its versions, one string at a time on the CPU. neural/README.md says how a
  string becomes a vector.
- `calibration` (JSON) is the benchmark's numbers for this configuration (neural/BENCHMARK.md):
  the cosine quantiles of pairs whose relation is known, from reference data. Read a cosine
  against them: what counts as "near" for a typed answer is the sink's to decide, on its data.

**To compare a string that is not in the file**, a typed answer: normalize it by the
`meaning_rule`, then embed it with the recipe, `prefix` included. The chosen configuration gives
Qwen3-Embedding an instruction, so every string is embedded as `Instruct: ...\nQuery:` followed
by the string. `neural/.venv/bin/python -m neural embed-strings <key>` does all of that but the
normalizing, for a JSON list of strings on stdin. Check the runtime first: embedding an accepted
meaning must give back its published vector, bit for bit in the recipe's runtime, and within a
cosine of 0.9999 in another.

On 2026-09-25: 22,753 vectors of 1,024 dimensions (4 KB each, 93 MB of the file), from
`qwen3-embedding-0.6b-instruct`, Qwen3-Embedding-0.6B given an instruction, which the benchmark
chose. Its calibration, as cosine quantiles (5, 25, 50, 75, 95%):

| pairs | quantiles |
|---|---|
| two glosses of one JMdict sense (near) | 0.45 0.58 0.68 0.78 0.90 |
| two unrelated glosses (far) | 0.28 0.35 0.40 0.46 0.57 |
| two meanings of one WaniKani subject | 0.46 0.60 0.72 0.83 0.95 |
| the primary meanings of an `antonym` pair | 0.34 0.42 0.49 0.56 0.67 |
| a word, and the same word missing a letter | 0.45 0.58 0.73 0.88 0.96 |

So opposites sit between near and far (above and below 0.53, big and small 0.56), while
roughly and approximately score 0.83, and attain and gain 0.74.

### `close_meaning`

```json
{"a_accepts_b_meaning": false, "a_meaning": "territory", "a_ranks_b": 1,
 "b_accepts_a_meaning": false, "b_meaning": "region", "b_ranks_a": 5, "cosine": 0.8297}
```

Two subjects whose accepted meanings are near, by the model, without sharing one (a shared one
is `shared_meaning`, and the pair is left out here). For each subject, every other subject is
ranked by the closest pair of their accepted meanings, and a pair is kept when either ranks the
other among its 10 nearest. `a_meaning` and `b_meaning` are that closest pair, normalized;
`cosine` is the model's, to four places; `a_ranks_b` is b's rank among a's nearest, counted from
1 with equal cosines sharing a rank, or null where b is beyond what the vectors file lists for
a's meanings (each meaning's 100 nearest strings). The ranks are over subjects, so the many
subjects that take "region" tie.

`a_accepts_b_meaning`: would a mark `b_meaning` right, by the device's check ("Meaning
comparisons")? The two share no accepted meaning, so it holds only where b's closest meaning is
a near miss of one of a's, and a does not blacklist it: radical ハ (Fins) takes 元気's "fine". **A
confusion of a with b through that meaning then never becomes a marked error on a.**
`b_accepts_a_meaning` is the same from b's side, and the two can differ, since the tolerance is
the accepted meaning's: "cats" takes "cat", and "cat" takes no edit.

That is 領 and 域, TAXONOMY.md §11c's case: 域 is 領's nearest subject, and 領 is 域's fifth.

On 2026-09-25: 76,185 pairs, 26,299 of them within both sides' 10 nearest. Cosines run from
0.52 to 0.996 (5, 25, 50, 75, 95%: 0.68, 0.75, 0.81, 0.87, 0.96). Word and word 41,688, kanji and
word 23,663, radical and word 4,793, kanji and kanji 3,058, the rest 2,983. The median subject
has 14; the most have many meanings or very general ones (一杯 122, 乙 109 as a word and 90 as a
kanji, あの 99, その 98), so filter on the ranks to keep the pairs both sides agree on. 518 of
WaniKani's 2,605 anticipated confusions now name `close_meaning` in `also`. In 10,524 pairs
(13.8%) one side or both would accept the other's closest meaning: a takes b's in 6,398, b
takes a's in 8,402, both in 4,276. Counted from the side of every WaniKani word, 12,401 of its
114,075 close neighbours (10.9%) are ones it would accept.

What it explains, in TAXONOMY.md's terms: M1 and M9 on the meaning axis, where the learner's
English is the map. Not M3: opposites score between near and unrelated, and `antonym` says
which they are.

What it does not do: judge a typed answer. 得 answered "attain" (TAXONOMY.md §11c) is no
`close_meaning` pair of 得 and 達, whose English does not rank each other that near. The
question there is how near the typed "attain" is to 得's own meanings (gain 0.74, acquire 0.73:
near, by the calibration), which the sink asks of `meaning_vector` with the typed answer embedded
the same way.

## Where the parts sit (phase T6)

BRIEF.md's T6. WaniKani's component lists say which parts a kanji has, not where they sit, and
they are mnemonic units rather than drawn ones (域 is 一 + 口 + 土 + 戈 there, with no 或). KanjiVG
(`kanjivg`) draws each kanji as a tree of **elements**, each with its **position** in its parent.
From it: where each part of each WaniKani kanji sits, how rare each part is, and two relations
between kanji, the same part in the same slot and a look-alike part in the same slot. The sink's
replay found that "shares a part" misleads both ways: 両 outranked 領 for 域 answered りょう
through 一, which 68 subjects use, while 敵 answered まい (枚) is caused by the common 攵, which
sits on the right of both.

| type | dimension | directed | between | in words |
|---|---|---|---|---|
| `same_slot_part` | visual | — | kanji, kanji | the same part in the same place: 域 and 地 (土 on the left), 敵 and 枚 (攵 on the right), 領 and 頭 (頁 on the right) |
| `similar_slot_part` | visual | — | kanji, kanji | look-alike parts in the same place: 吟 and 冷 (今 and 令 on the right) |

**Paths and slots.** An element's **path** is the positions from the top of the tree down to
it, joined by `/`: `left`, `right/top`. KanjiVG's positions are `left`, `right`, `top`, `bottom`,
`middle`; for enclosures, the enclosing part and what it encloses: `kamae`/`kamaec` (門, 国),
`tare`/`tarec` (广, 厂), `nyo`/`nyoc` (⻌, 走); and a few rarer marks (`⿵A`, `⿶1`...). A group
KanjiVG does not place is `-`: its strokes interleave with its siblings' (両's 一, 冂 and 山), or
it fills its parent (領's 頁 holds 貝, unplaced). **A slot is a path with no `-` in it.** Only
slots count for the two relations: an element in an unplaced group has no place to share.

**Elements are characters, not subjects.** `layout_element` links an element to the WaniKani
kanji and radical written with the same character, where there is one; many elements are
neither (或, 啇, 氵 as KanjiVG spells the form).

### `layout (subject, position, element, path, depth, strokes, parts, original)`

Every group of every WaniKani kanji's KanjiVG tree, in KanjiVG's order (`position`), except the
kanji itself.

| column | |
|---|---|
| `element` | the character KanjiVG names (`kvg:element`), or NULL for a group that only places its children (領's `left/bottom`, which holds 一 and 卩) |
| `path`, `depth` | as above; `depth` is the number of steps from the top, 1 for the kanji's own parts |
| `strokes` | JSON: the element's strokes as `[first, last]` runs in writing order, `[[1,3]]` |
| `parts` | JSON: when KanjiVG splits an element in parts around another (或's 戈 goes round 口 and 一), the part numbers merged into this one row, whose `strokes` then has several runs (`[[4,4],[9,11]]`); NULL for a whole element |
| `original` | `kvg:original`: the character this form stands for (攵 for 攴), or NULL |

KanjiVG draws 57 of WaniKani's kanji as a single element (一, 二, 人...): they are in KanjiVG and
have no rows.

### `stroke (subject, stroke, type, path, points)` (T6.1)

Every stroke of every WaniKani kanji KanjiVG draws, as KanjiVG draws it: KanjiVG's work, under
CC BY-SA 3.0 (SOURCES.md). The stroke numbers are the ones `layout.strokes` uses, and a writer's
stroke order: a kanji whose KanjiVG numbering is not 1 to n in order is left out and noted
(`kanjivg_strokes_not_numbered_in_order`).

| column | |
|---|---|
| `stroke` | the stroke's number in writing order, from 1 |
| `type` | its form, KanjiVG's `kvg:type` (㇐, ㇑, ㇒, ㇏, ㇔, ㇕…; sometimes two, `㇔/㇏`), or NULL |
| `path` | the stroke's drawing as KanjiVG gives it, an SVG path (`M…c…`) in KanjiVG's 109 × 109 viewBox |
| `points` | JSON: the same path flattened, `[[x, y], …]` in the same viewBox, each curve cut into 8 straight pieces and rounded to 0.1, so a reader needs no SVG path parser |

Sumi draws a kanji in a cell with a margin of 12% on every side (its `cellTransform`), so a point
here is at `0.12 + x × 0.76 / 109` of the cell across, and likewise down: that is how a writer's
ink (in the cell's units) and these strokes line up.

### `layout_element (element, kanji, radical, in_kanji, in_kanji_top_level)`

Each element that appears in a WaniKani kanji: the WaniKani kanji and radical with the same
characters (NULL where none), and **its rarity**: how many WaniKani kanji contain it at any depth
(`in_kanji`), and as one of their own top-level parts (`in_kanji_top_level`). 口 is in 448 kanji,
83 of them at the top level; 攵 in 39, 19 at the top level. Weight a shared element by these, or
by the relations' `kanji_at_path`.

### `similar_part (a, b, evidence, sources)`

Pairs of elements that look alike, `a < b` by character, found two ways:

- **Elements that are themselves WaniKani kanji**, joined by a whole-character look-alike
  relation the file already has between those kanji: `visually_similar` (WaniKani's own list) or
  `shape_neighbour` (T3's sources). The evidence carries those relations' evidence, as they give
  it, under their type names.
- **Pairs from `curated/look_alike_parts.json`** (source `curated_parts`), this repository's
  reviewed list of parts that are known to be confused and that no whole-character source can
  compare, because at least one of each pair is not a kanji: 氵 and 冫, 亻 and 彳, 礻 and 衤, 扌 and
  木, 疒 and 广, 廴 and ⻌, 或 and 咸... (20 pairs). The evidence carries the entry's `note` and
  `example`, two WaniKani kanji with the two parts in one slot. Every entry is checked at each
  build: both parts must be in WaniKani kanji, and the example must hold. An entry that fails is
  left out and named in the manifest's notes (`listed_look_alike_parts_left_out`).

`a_subject` and `b_subject` are the WaniKani kanji written as each element, or null. `found_by`
lists which of `curated_parts`, `shape_neighbour` and `visually_similar` say so, and `sources`
names every source behind them.

```json
{"a_subject": 20760, "b_subject": 20770, "found_by": ["shape_neighbour", "visually_similar"],
 "shape_neighbour": {"found_by": ["kanjidist_transport", "kanjium_lookalikes", ...], ...},
 "visually_similar": {"listed_by": [...]}}
```

Of the 360 elements that are not WaniKani kanji, only those the reviewed list names have
look-alikes. A measure over KanjiVG's own strokes for the rest is proposed, not built (*Coming
later*). And a published list is its source's cut, not a judgement (`shape_neighbour`, above):
3,854 of the 4,073 pairs come from `shape_neighbour` alone, 1,309 of them from kanjidist's
list alone. Filter on the evidence.

### `same_slot_part`

```json
{"via": [{"element": "攵", "path": "right", "depth": 1,
          "kanji_at_path": 19, "kanji_any_depth": 39, "kanji_top_level": 19}]}
```

Each element the two kanji have in the same slot, **outermost only**: when both have 攵 on the
right, 攵's own parts (𠂉 at `right/top`, 乂 at `right/bottom`) are inside it in both and are left
out. `kanji_at_path` is how many WaniKani kanji have this element in this slot, the rarity that
matters here (土 on the left: 29); `kanji_any_depth` and `kanji_top_level` are the element's
counts from `layout_element`. Entries are ordered by depth, then path.

A shared element counts only where both kanji place it the same way: 口 on the left of 味 and at
the bottom of 古 is not a shared slot, nor is 口 on the left of 味 and inside 或 in 域. The
common parts make the most pairs (氵 on the left alone makes 5,886), so a consumer weights by
`kanji_at_path` rather than counting.

### `similar_slot_part`

```json
{"via": [{"a_element": "令", "b_element": "今", "path": "right", "depth": 1,
          "found_by": ["shape_neighbour"], "a_kanji_at_path": 3, "b_kanji_at_path": 1}]}
```

Each pair of look-alike elements (`similar_part`) that the two kanji have in the same slot, `a`'s
element first, outermost only, with `found_by` from `similar_part` and each element's rarity in
that slot. `sources` names KanjiVG and every source behind the look-alike judgements kept. Two
kanji can have both relations (the same part in one slot, look-alike parts in another).

**What it cannot reach.** BRIEF.md hoped for 域 and 感 through 或 and 咸. The reviewed list
names 或 and 咸, which links 域 with 減 (both on the right) and 惑 with 感 (both on top), but not
域 with 感: 或 sits on the right of 域 and 咸 on the top of 感. And a part inside a group KanjiVG
leaves unplaced is in no slot at all: 受's ⺤ and 学's ⺍ share an unnamed top group with 冖, so
受 and 学 are not linked, while 妥 and 単, whose tops are placed, are.

On 2026-09-28: 34,055 pairs, 10,205 of them through the reviewed list alone. 得 and 伺, which
WaniKani expects to be confused (得 blacklists 伺's "Inquire"), are among them (彳 and 亻 on the
left).

## The atlas (phase T7)

BRIEF.md's T7. **Terrain** is still this file's relations between subjects. The **atlas** is a
set of 2-D **maps**, one per way of saying what "near" means, each placing every subject at a
point and cut into named **regions** at several levels. (The sink's page that draws a map is
the *landscape*; anything learner-derived drawn over a map, *height*, is the sink's and never in
this file.)

**A position is never a relation, and a region is not either.** A map position blends several
similarities into one place, which is exactly why it must not stand in for any of them. The
atlas is for drawing and grouping. **A consumer that wants to know whether two subjects are
confusable reads `relation`, not map distance**: on the `shape` map nearly a fifth of all
subjects are nearer 敵 than 枚 is, while `relation` has them sharing 攵 on the right
(`same_slot_part`).

| map | what "near" means | regions (levels) |
|---|---|---|
| `meaning` | the primary meanings' vectors (T4a's model) are near | 24, 96, 320: Ward's clustering of the vectors, joining only groups that touch on the map (T7.2) |
| `shape` | linked by the visual and component relations: `has_component`, `same_slot_part`, `shape_neighbour`, `shared_component`, `similar_slot_part`, `visually_similar` (a word by its kanji) | 64, 260, and the 60 kana-only words apart: communities of those relations (T7.1's, kept) |
| `graph` | linked by any relation | 24, 96, 320: Ward's clustering of the relation rows t-SNE was given, joining only groups that touch on the map (T7.2) |

**Regions that hold together (T7.2).** On `meaning` and `graph` every region is one piece on the
map: the cut joins two groups only where they touch (either among the other's 8 nearest on the
map), with the map's islands joined by single bridges, so a region crosses at most a bridge and
never jumps the map. On `shape` regions are scattered, as they always were (no way of drawing it
kept them both whole and coherent): `pieces` says so, region by region, so a consumer knows not
to fill them as territories.

**Cut once, then stable.** The maps are not computed by the build. They are cut from one terrain
file by `python -m atlas cut` (atlas/README.md), stored as an atlas file and pinned like a
dataset (`source` key `atlas`; `meta.atlas_version`). Every later build carries the same cut:

- **A subject the cut placed never moves**, and keeps its region, whatever WaniKani adds, edits
  or hides. (Its relations can change; its place does not.)
- **A subject new since the cut is placed** (`placed = 1`) at its nearest cut subjects in the
  map's own terms. On `meaning`, the cut subjects whose primary meaning is among its primary
  meaning's nearest by the model (the vectors file's lists, as `close_meaning` uses, up to 10,
  weighted by cosine). On `shape` and `graph`, its region from the cut subjects those relations
  link it to, and its point from the 10 whose links overlap its own most (each counting itself:
  |A ∩ B| / √(|A| |B|)), since the regions are communities of links and the picture was drawn
  from those rows. Its finest region is the one its neighbours weigh most in; its position their
  weighted mean within that region, moved to the nearest free point on a grid of half gaps. A
  subject with no link on `shape` joins its unlinked region; one with no vector yet is placed on
  `meaning` by its relations, and noted in the manifest. **On `meaning` and `graph` (T7.2)** the
  neighbours are averaged only if they sit together (within 0.1 of their mean); scattered ones
  are not: the largest group of them that sit together (single linkage at 0.05), or the nearest
  alone. The region is then the one most of the 8 cut subjects nearest its point are in, so it
  joins the region it lands in; where that is not the region its source neighbours chose, the
  position is `flagged`. Placed as if new, 1,000 subjects the cut
  placed land back in their own fine region 86% of the time on `meaning`, 77% on `shape` and
  81% on `graph` (T7.2-REPORT.md; T7.1's atlas, with larger fine regions: 82%, 74% and 94%).
- **A subject WaniKani has hidden** (or above the account's levels) is left out. Its point stays
  taken, so no placement depends on its having gone.
- So adding a subject moves no other, and removing one moves no subject the cut placed. Two
  exceptions, both among placed subjects: one whose anchors include a subject later hidden may
  move, and a placed subject yields its point to a placed subject of lower id within one gap
  (WaniKani numbers new subjects upwards, so a new subject never displaces an earlier one).
- **A subject whose source has changed since the cut** (its primary meaning on `meaning`; its links
  of the map's types on a relation map) keeps its point and region and is marked `stale`, with
  how far its source neighbourhood has moved (`source_shift`). A reworded mnemonic changes nothing.
- **A deliberate re-cut is a new atlas version**, and so a new terrain version. `python -m atlas
  match` says which regions of the new one continue, split, merge or are new: region ids mean
  something only within one atlas version.

### `atlas_map (map, recipe)`

`recipe` (JSON) says exactly how the map was made: `atlas` (the version), `input` (the terrain
version and file hash it was cut from, the subject count), `source_space` (`kind`
`meaning_vectors` with the model, or `relations` with the `types`), `layout` (t-SNE's
parameters, seed, one thread, the SVD features, normalisation, the spreading and how far it
moved subjects, the unlinked rows), `regions` (the method, and **each level's check**:
`alike` against `random_groups`, `regions_more_alike_than_random_groups_of_their_size`,
`worst_region`, `earns_its_place`, `picture_agreement`, and since T7.2 `off_main_piece` (the
share of members off their region's main piece on the map), `regions_in_more_than_one_piece`,
and on the touching maps `islands` and `regions_in_more_than_one_piece_with_the_bridges` (0); and
any level `not_published`; `touching`: whether the map's regions join only where they touch), `names`
(the stop words), `drawing`. `layout.separation.gap` is the map's own gap (below). The atlas
file also records the libraries' versions, the rules that chose the level counts and the gaps
(BRIEF.md T7.1), and the machine.

### `atlas_level (map, level, name, regions, description)`

| level | name | `meaning`, `graph` | `shape` |
|---|---|---|---|
| 1 | `broad` | 24 | (not published) |
| 2 | `middle` | 96 | 64 |
| 3 | `fine` | 320 | 260 |

On `meaning` and `graph`, David's counts (BRIEF.md T7.2), every level of which passes the check
below on the terrain file of the cut and on the 2026-09-17 subjects; on `shape`, T7.1's (chosen
by its rule; T7's were 12, 48 and 200). So a level's size differs between `shape` and the others. A level keeps its number and name on every map. **A
level is published only if it earns its place**: its regions' members are more alike in the map's source space (cosine on `meaning`,
the share of the region a member is linked to on the others) than every one of 200 random
partitions with the same region sizes, and each region more alike than 95 of 100 random groups
of its own size. One region no more alike than a random group would join unrelated subjects:
`shape`'s broad level has one of 2,610 subjects and is missing (so `shape`'s middle regions have
no parent). `regions` counts the linked regions; `description` gives the level's figures and,
for all but the finest, says it is looser by design. **A coarser level is a grouping for drawing
and zooming out, never a relation.**

### `atlas_region (map, level, region, parent, name, x, y, radius, linked, members, pieces)`

- `region`: unique within the map, across levels, numbered coarsest first; within a level, in
  the order of the parent and then of the smallest member id.
- `parent`: the region at the next coarser published level that holds all of this one, or NULL
  at the coarsest. **Every region is made of whole finer regions.**
- `name`: its members' three commonest English words, from their primary meanings, without the
  words that only make a phrase ("to", "something"): `horse, chicken, meat`. Fixed at the cut.
- `x`, `y`, `radius`: **for drawing only**. The member nearest the members' mean position, and
  the distance within which 80% of them lie, at the cut. On `shape` a region can be several
  islands on the picture; on `meaning` and `graph` it is one piece.
- `linked`: 0 for the region of the subjects no relation of the map's types reaches (on
  `shape`, the kana-only words, set in rows below the map); it is a region at every level, and
  its members are alike only in having no link. 1 otherwise.
- `members`: how many of this file's subjects are in it, at its level.
- `pieces` (T7.2): how many pieces its members, as cut, make on the map, where two subjects touch
  when either is among the other's 8 nearest (no bridges between islands counted). 1 for nearly
  every region of `meaning` and `graph` (a few span two islands, joined by a bridge), many for
  `shape`'s; NULL for the unlinked region, and in a file whose atlas predates T7.2.

### `atlas_border (map, level, a, b, touching)`

T7.2. The pairs of regions at one level that touch on the map, `a < b`, and `touching`: how many
pairs of their members (as cut) touch, each pair once. "Next door", for moving across a map; on
`shape`, whose regions are scattered, it says little. **A border is a drawing and navigating aid,
never a relation**: two regions that touch on the picture are not thereby related.

### `atlas_position (map, subject, x, y, placed, stale, source_shift, flagged)`

Every subject in the file, on every map, once. `x`, `y` in map units: the cut centres the map on
its median and scales it so 99.5% of coordinates are within 1; no two subjects are closer than
the map's gap, `layout.separation.gap` in its recipe: 0.009 on `meaning`, 0.007 on `shape`,
0.0075 on `graph` (the cut pushes apart pairs within it, and placement keeps it). `placed` is 1
for a subject new since the cut. T7.2:
- `stale` 1: a subject the cut placed whose source has changed since (its primary meaning on
  `meaning`; its links of the map's types on a relation map; a new word through a kanji changes
  the kanji's links). Its point and region are as cut. `source_shift`: the share of its nearest
  subjects at the cut (10, by the placement's own rule) no longer among them; NULL when not stale.
- `flagged` 1: a placed subject that landed in a region other than the one its source neighbours
  chose (on `meaning` and `graph`). `terrain diff` and every `bin/build --api` print the drift
  table: per map, how many are placed, stale and flagged; above 2% flagged, a re-cut is due, as a
  person's decision.

### `atlas_member (map, subject, region)`

Each subject's region at the map's finest level. Coarser membership follows `parent`:

```sql
-- 犬's region at every level of the meaning map
WITH RECURSIVE up(region) AS (
  SELECT region FROM atlas_member WHERE map = 'meaning' AND subject = 29010
  UNION ALL
  SELECT r.parent FROM atlas_region r JOIN up ON r.map = 'meaning' AND r.region = up.region
   WHERE r.parent IS NOT NULL)
SELECT r.level, r.name FROM up JOIN atlas_region r ON r.map = 'meaning' AND r.region = up.region;
```

On 2026-10-04 the three maps hold all 9,409 subjects, from the cut `atlas-1e57d760d12d` (build
`v1-87016fa619cd`; T7.2-REPORT.md has its figures, T7.1-REPORT.md and T7-REPORT.md the earlier
cuts'). Its positions are `atlas-43ba67046a67`'s, byte for byte; its regions on `meaning` and
`graph` are new.

## Words a kana apart, and which relations are pair links (D31)

terrain-fit's round 6 (its `docs/REPORT-6.md`, 2026-11-15) asked, for each wrong answer, whether
the typed text was a specific neighbour's answer, and whether that depended on the learner knowing
the neighbour. A relation where a *known* neighbour draws the wrong answer, and an unknown one
does not, is a **pair link**: fair grounds for a pair drill or a mix-up entry. One where unknown
neighbours draw it too is a **property of the item**. D31 records the outcome. Two things follow
for this file: one new relation, and the cut below, which is advice to consumers. Nothing was
removed: the sink's reading split, replay and second opinion still read `close_meaning` at every
cosine and `near_synonym`.

| type | dimension | directed | between | in words |
|---|---|---|---|---|
| `sounds_alike` | phonological | — | word, word | their readings are one kana apart: 求める もとめる and 認める みとめる, 要因 よういん and 用意 ようい |

### `sounds_alike`

```json
{"via": [{"a": "あげる", "b": "さげる", "change": "consonant", "position": 0}],
 "a_count": 3, "b_count": 3}
```

From WaniKani's word readings alone (katakana read as hiragana). Two words sound alike when a
reading of each, both of three kana or more, differ by one kana, and the kana passes the gate:

- `vowel`: a kana changed, keeping its consonant, voicing aside (もとめる, みとめる; じざい,
  じせい);
- `consonant`: a kana changed, keeping its vowel (あげる, さげる; そうごう, とうごう);
- `extra_kana`: one reading has one kana more, anywhere (よういん, ようい). `position` is in the
  longer reading; elsewhere it is where the kana changed.

ん, っ and ー have no vowel, so a change to or from them does not pass. A change that keeps
neither consonant nor vowel does not pass (つげる, さげる). Not related this way: two words that
share a reading (`shared_reading` holds that), and two words where any two of their readings
differ only by length, voicing or a small っ (倒産 とうさん and 登山 とざん). Round 6 tested that
second kind separately and it had no weight. `via` lists every pair of readings that passes.
`a_count` and `b_count` are how many words each side sounds alike to, the hub count, as
`group_size` is elsewhere: a short reading can have many (the most is 53).

**Why the gate.** Round 6 tested "one kana apart" with no gate on the kana: 18,913 pairs, a
median of 3 per word, up to 58. On word readings a learnt sound-alike owned the wrong answer 10
times in 207 chances, about 1 in 20; a learnt word the terrain does not relate, about 1 in 9,000.
The gate halves the pairs to 9,041 (median 1 per word, 1 in 10 words 8 or more), keeps 7 of the 9
wrong readings a learnt sound-alike caught, and raises that rate to 8 in 107. It was chosen after
looking at the same answers, so the planned repeat of round 6 is its test. Requiring four kana
instead would have kept 2 of the 9. On word meanings the relation catches nothing of its own:
nearly every pair it catches there also shares a kanji. Read it as a reading-axis relation.

### The cut: which relations are pair links

What round 6 found, for a consumer choosing links for pair drills and mix-up lists. "Short list":
the kanji with the fewer `visually_similar` partners has 6 or fewer. Ranks are `a_ranks_b` and
`b_ranks_a` under `shape_neighbour`'s `yencken_stroke_edit`, `yencken_yeh_li` and
`kanjidist_transport`, best of them.

| | pair link | not a pair link |
|---|---|---|
| kanji, by shape | `visually_similar` on a short list; `shape_neighbour` at rank 1 to 3; `same_slot_part` with `kanji_at_path` 15 or fewer. On kanji meanings also `shape_neighbour` at rank 4 to 10 and `shared_component` with `group_size` 15 or fewer | `shape_neighbour` past rank 10 and `similar_slot_part` showed nothing. On kanji readings the wider look-alike family draws wrong answers from unknown kanji too: a property of the item |
| words, by meaning | `close_meaning` with `cosine` 0.90 or more | `shared_meaning`, `near_synonym` and `close_meaning` under 0.90 are evidence about the item's English, not the pair. `antonym` had no weight |
| words, by sound | `sounds_alike` on readings | — |

Rows that had no verdict at round 6's size (`similar_slot_part`, rank 4 to 10 and past 10 on
readings, the common slots and parts) are for the repeat to settle. The file keeps every
relation either way: this cut is advice, and the consumer applies it.

## Meaning comparisons

`meaning_rule` `tsurukame-answerchecker-meaning-v1` is the fork's AnswerChecker, reproduced:

- Normalize: trim whitespace, lowercase, turn `-` into a space, and drop `.`, `'` and `/`.
- The distance is Levenshtein with adjacent transposition (optimal string alignment, as in
  `NSString+LevenshteinDistance.m`).
- The tolerance is measured on the accepted meaning: 0 edits up to 3 characters, 1 up to 5,
  2 up to 7, and 2 + ⌊n/7⌋ beyond. So acceptance is one-way: "cats" takes "cat", and "cat"
  takes no edit.
- **The device's check** (`checkAnswer`'s meaning branch), in its order: an exact blacklisted
  meaning is wrong, whatever it is near; an exact accepted meaning is right; then one within
  the tolerance of an accepted meaning is right too, as a near miss.

So "the same answer" means here exactly what it means on the device. Which behaviour each flag
follows:

| flag | where | follows |
|---|---|---|
| `a_accepts_all_of_b`, `b_accepts_all_of_a` | `shared_meaning`, `twin` | exact, normalized match of the lists, with no tolerance and no blacklist |
| `a_accepts_all_of_b_within_tolerance`, `b_accepts_all_of_a_within_tolerance` | `shared_meaning`, `twin` | the device's check, on every accepted meaning of the other side |
| `a_accepts_b_meaning`, `b_accepts_a_meaning` | `close_meaning` | the device's check, on the other side's closest meaning |
| `within_typo_tolerance_of` | `anticipated_confusion` | the tolerance alone: which of a's meanings the blacklisted text is a near miss of |
| `accepted` | `subject_meaning` | WaniKani's list: every meaning but a blacklisted one |

**No flag follows the learner's own synonyms.** The device also accepts the synonyms a learner
adds (WaniKani's study materials), exactly and within tolerance, as it does WaniKani's accepted
meanings. They are the learner's, and this file holds nothing of the learner's, so every flag
here follows WaniKani's lists alone. A consumer that has them (the sink) adds them itself. A
synonym only adds to what an item accepts, so it can turn a visible pair hidden, never the
reverse; and one that is among the item's blacklisted meanings does nothing, since the device
checks the blacklist first (the fork's `ios/AnswerChecker.swift`, read 2026-09-25).

## The manifest

`terrain-<version>.manifest.json` describes one build: `file`, `sha256`, `bytes`, `version`,
`format_version`, `phases`, `builder`, `built_at`, `environment` (Python and SQLite versions),
`private`, `notice`, `sources` (as in the file, plus, for `wanikani`, the `input` (`cache` or
`api`), its path, the row count, the watermark (`updated_after`), and the cache file's hash or
the account's `levels_granted`), `counts` (subjects by type, relations by type, word readings, alignment segments,
kanji_info rows, the answer lists, reading agreement, dictionary English by `lookup` and the
subjects that have it, the meaning vectors, T6's layout, and T7's `atlas`: its version and, per
map, how many positions came `from_the_cut`, how many were `placed`, `left_out` or
`not_placed`), `hubs` (the largest groups), and `notes`.
`built_at` is the only field that differs between two builds of the same inputs; two builds of
one version from different WaniKani snapshots also differ in the `wanikani` source's record
(meta, above).

`notes` is what the build noticed and did not turn into relations, with examples: stale
amalgamation lists, blacklist entries no other subject accepts (328), transitivity candidates
without a shared stem, one-way visual listings; and for T3, what each source says about kanji
and words WaniKani does not teach (`*_outside_wanikani`), JMdict cross-references that fit no
entry or several, the words WordNet does not have, and one flashcard that lists its own kanji;
and for T4a, the words with no dictionary English, kana words that fit several entries, and any
meaning the vectors file has no vector for; and for T7, a subject that could not be placed on a
map (`atlas_subject_not_placed`), or was placed by the other kind of source space
(`atlas_placed_by_the_other_space`). It describes the build rather than kanji, so it stays out
of the file.

## The format fixture

`fixtures/terrain-format-fixture.sql` is a complete terrain file as SQL: the schema, then
every row. It was built by the real builder from the hand-built subjects in
`tests/fixture_subjects.py`: 107 subjects around 交ぜる/交じる, 挙がる/挙げる, 上/下, 出, 越,
外 and 未/末, words that show each alignment case (手紙, 学校, 発表, 三つ, 大人, 早々, 〜人,
放送する, アメリカ人, and the unaligned 可愛い and 二台), and for T3 早い/速い and 愛/愛する. The
T3 sources are excerpts cut to those subjects (`tests/fixture_wider.py`), and JMdict's excerpt
keeps the glosses of four entries, for T4a's dictionary English (`tests/fixture_sources.py`).
Its meaning vectors are **a stand-in, not a model**: each meaning's character trigrams hashed
into 16 dimensions (`tests/fixture_embeddings.py`), which its `embedding_model` recipe says. They
have the real vectors' shape, and put meanings that share letters near, so every T4a table and
`close_meaning` are there to test against; their cosines mean nothing. It holds every table,
every relation type, every T3 source, every `found_by`, `method`, `kind` and change, every
`reading_agreement`, and every `lookup` but `kana`. Its atlas is **a stand-in too, not a cut**
(`tests/fixture_atlas.py`): positions from a hash of each id, regions by rule, in the shape of a
real atlas (the three maps, `shape` without a broad level and with an unlinked region), and two
of its subjects, 抹 and 大人, left out of it so that the build places them (`placed = 1`). Load
it with:

```sh
sqlite3 terrain-fixture.sqlite < fixtures/terrain-format-fixture.sql
```

Its `notice` says `FORMAT FIXTURE` and its builder is `format-fixture`, so that it changes only
when the format or the fixture subjects change. `tests/test_format_fixture.py` fails while the
committed copy is out of date.

## When WaniKani's data changes

A build is a function of one snapshot of WaniKani's subjects, and WaniKani edits its content,
about monthly. `bin/build --api` (T5) takes a fresh snapshot: it asks WaniKani only for the
subjects changed since the file's `wanikani_updated_after`, builds, and prints `diff` against
the previous build. Here is what
each kind of edit does to the next build, as `python3 -m terrain diff` reports it. Subject ids
are WaniKani's and are never reused, so every relation keeps its key across builds.

| WaniKani... | the next build |
|---|---|
| rewords a mnemonic, or you do reviews | the same version, byte for byte: prose is never decoded |
| adds a subject | its relations are added. Every relation through a hub it joins changes its `group_size`, which `diff` counts under "hubs only", apart from real changes. It is placed on each map of the atlas (`placed = 1`), and no other position moves |
| edits a subject's meanings, readings or parts of speech | its rows in the answer lists change, and relations derived from them are added, removed or changed |
| reorders a list | the answer lists' `position`s change, and no relation does. Component and visually-similar order show in the relations' `position` |
| re-decomposes a subject | its `has_component` rows change, and every `shared_component` or `shared_kanji` through its old and new parts |
| retires a subject | its relations disappear, and `diff` lists it under "subjects removed". A replacement is a removal plus an addition: nothing in WaniKani's data links the two. It leaves the atlas tables; its point stays taken |
| adds a meaning no subject had | it has no vector until the model runs again (`python -m neural embed`, which `bin/build --api` runs), which embeds only the new strings and makes a new vectors file, and so a new terrain version. Until then the manifest's notes name it (`meaning_without_a_vector`), and `close_meaning` does not see it |
| hides a subject | from the API, it leaves the next build as a retired one does. The fork's own sync never removes a subject it already holds, so a cache build keeps it |
| is asked by a free account | only levels 1–3 are fetched and built (`wanikani_levels_granted`); a refund on a lifetime account is seen at the next refresh, and the levels above 3 leave the cache and the build |

A simulation on the 2026-09-24 data, with five edits at once:

- A reworded mnemonic on 未 alone gave the same version.
- One new word containing 人 and 外 gave 123 new `shared_kanji` pairs, and 4,899 whose hub
  count moved.
- Adding the radical 木 to 末 gave 113 new `shared_component` pairs and one changed one, and
  6,441 hub moves through 木.
- Reversing 外's components changed two `position`s.
- Dropping 挙がる's blacklisted "To Raise" removed six anticipated confusions, one for each
  subject that accepts the meaning.

This is also why the component graph trusts each subject's own component list: when WaniKani
re-parts a kanji, it updates that list, and the radical's amalgamation list can lag. Radical 生
still lists 13 kanji that no longer contain it, 12 of which now use the rib-cage radical.

For consumers:

- **Record the terrain `version` beside anything derived from it** (a label in the sink, the
  device's rung-2 table), the way the kana diff's labels carry `label_version`. Then a past
  result can be explained or recomputed after WaniKani changes. Old terrain files are small
  enough to keep.
- **The tests notice.** `tests/test_real_cache.py` checks the brief's facts and the hand-built
  fixture against the cache, subject by subject. When WaniKani edits one of those subjects, it
  says which. The fixture is then updated deliberately, and `python3 -m tests.make_format_fixture`
  run.
- **A tool someone else uses** must hide what their subscription does not grant (SOURCES.md):
  keep a relation only if both of its subjects' `level` is within their `max_level_granted`.

## Coming later, and how it fits

- **Supporting nodes, when a consumer needs them.** T3 did not build them: every T3 relation
  it could make between WaniKani subjects is there, and what the sources say about kanji and
  words WaniKani does not teach is counted in the manifest's notes (for example, 6,772 of
  kanjidist's listings name a jōyō kanji WaniKani does not teach). If Sumi, which covers all of
  jōyō, needs them, they get a table `node (key, kind, ...)` whose key is typed, such as
  `jmdict:1358280` or `kanji:丼`. Their relations go in their own table, `node_relation`, never
  in `relation`. So `relation.a` and `relation.b` stay WaniKani subject ids, and no join on
  `subject_id` can ever meet a node by accident (BRIEF.md §3). When WaniKani starts teaching a
  word that was a node, its relations move to `relation` under the new subject id. The node
  keeps a pointer to that subject, so a diff shows the move rather than a loss.
- **Look-alike parts that are not kanji, beyond the reviewed list** (T6). T6-REPORT.md
  proposes a measure over KanjiVG's strokes, held until terrain-fit has tested
  `similar_slot_part`. It would add rows to `similar_part`, and so to `similar_slot_part`, with a
  new source, and change nothing else.
- **A re-cut of the atlas** is deliberate: a new `atlas_version`, and every position may move.
  Worth doing when many subjects have been placed rather than cut, or when a relation type the
  maps read is added. It runs T7.1's two sweeps first, so the level counts and gaps are chosen by
  their rules again (atlas/README.md). A `sound` map (reading bigrams, optional in BRIEF.md T7) would be a fourth
  `atlas_map` row and nothing else.
- **T4b, the sense graph** (BRIEF.md §6), waits for its gate: the sink's annotations where
  the learner searched past the suggestion list. With `close_meaning` built, the question
  becomes how many of those pairs neither T1–T3 nor `close_meaning` links. Only those are what a
  graph of Japanese senses could add.
