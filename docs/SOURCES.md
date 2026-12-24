# Sources and their terms

BRIEF.md §4 asks for every licence to be checked rather than assumed, and for a record of what
was checked and when. This is that record. Paraphrases below, not legal advice: re-read the
source before anything is published.

**What the build uses today (T1 to T7): WaniKani's subject data, this repository's own
reviewed list of three transitivity pairs, English Wiktionary's Japanese verb pairs, JMdict,
JmdictFurigana, KANJIDIC2, Japanese WordNet, five of Kanjium's files, three of Yencken's, one
of kanjidist's, T4a's meaning vectors, which a pinned embedding model made from WaniKani's
meanings, KanjiVG and this repository's list of look-alike parts (T6), and T7's atlas, cut from
a terrain file (re-cut by T7.1).** Because of WaniKani, every terrain file is private, and stays on the
machines of whoever built it. `sources.lock.json` pins every public dataset by version and sha256, and
`python3 -m terrain fetch` downloads them into `sources/` (gitignored). The meaning vectors and
the atlas are pinned the same way, in `made.lock.json` (gitignored too), but made here, by `neural/`
and `atlas/` (below).

## Used by the build

### WaniKani subject data

| | |
|---|---|
| Read from | WaniKani's API, the input (T5: `/user` and `/subjects`, with the user's own read-only token, into a private cache in `sources/wanikani-api/` that keeps only the fields the build reads); or, deprecated since T5.1, the fork's local cache, its `subjects` table and its subjects' watermark: `../tsurukame/local-fixtures/local-cache.scrubbed.db` |
| Identity | The sha256 of every subject as decoded (the manifest also records the API account's levels, or the cache file's own hash). The API is the input; the fork's cache is deprecated (T5.1): it lacks the four parts of speech the fork drops, so it reads different subjects |
| Checked | 2026-09-24: the API reference's [Respecting Subscription Restrictions](https://docs.api.wanikani.com/20170710/#respecting-subscription-restrictions), and the [Terms of Service](https://www.wanikani.com/terms) (last updated 2023-05-25). 2026-09-27, for T5: the reference's Authentication, Rate Limit, Caching, Conditional Requests, `updated_after` and Subscription sections, from the page itself |
| Redistributable | **No** |

What they say, paraphrased:

- **API reference, Respecting Subscription Restrictions.** The data about your own progress
  (assignments, study materials, review statistics) is yours. The content of subjects is not:
  WaniKani's staff wrote the mnemonics, hints and relationships, and copyright covers them.
  Using them to learn on your own is fair use. A tool that other people use may not be for
  profit, and must respect each user's subscription: `max_level_granted` (3 or 60) caps the
  subjects they may see, and WaniKani refuses lessons and reviews above it. The page gives both
  rules as following from the Terms.
- **Terms §F, intellectual property.** Tofugu and its licensors own the intellectual property in
  the website and the service.
- **Terms §C.4, usage limits.** No reproducing, duplicating, copying, selling, reselling or
  exploiting any part of the service without Tofugu's express written permission.
- **Terms §G, API terms.** Use of the API, including through third-party apps, must follow the
  Terms and the Privacy Policy. Abusive request volumes can get an account suspended. Tokens
  must not be shared to get around rate limits. The API must not be used to download data for
  spam. Tofugu offers paid access for high volumes or resale.

What that means here:

- **The terrain is built for David's own study,** which is the fair use the API reference
  describes. BRIEF.md §4's "personal use" was right.
- **"Relationships" are named as WaniKani's content.** Every T1 relation comes from WaniKani's
  component lists, visually-similar lists and answer lists, so the file stays private: no
  WaniKani-derived file is published or shared. The one exception, David's decision of 2026-10-11:
  backups on a private repository's GitHub releases, readable only by him (BRIEF.md §4). A public variant would have to contain
  nothing derived from WaniKani. Since T3a the file also holds every subject's readings,
  meanings and parts of speech as text: more of WaniKani's content, and the same rule.
- **If a consumer is ever used by someone other than David** (a shared build of the fork, a
  released Sumi), nothing may be for profit. Relations that touch a subject above that user's
  `max_level_granted` must be hidden too. `subject.level` makes the filter possible: apply it to
  both ends of a relation.
- **T5 applies that rule in the build itself** (2026-09-26, David): the code may be published,
  never a built file, and each user builds their own terrain from their own account. From the
  API, only subjects at or below the account's `max_level_granted` are fetched, kept or built
  (a subscription of type `unknown` counts as free, as WaniKani's reference says), and `/user`
  is read again on every refresh, since even a lifetime subscription can be refunded. The file
  records the line in `meta.wanikani_levels_granted`. The reference's other requests are kept
  too: subjects cached, asked for with `updated_after`, conditionally, under the rate limit.
- **The API has no way to say what a token may do**, so a token with write permissions cannot
  be refused. README.md says how to make a read-only one, and the build only ever reads.

The file enforces privacy where it can. The `source` row says `redistributable = 0`, and both the
file's `meta.notice` and the manifest begin with "PRIVATE".

**Corrected 2026-09-24.** The first version of this file said the terms held no personal-use
clause and no licence at all. That was wrong. I had relied on a summary of the API reference
which reported no terms there, and missed this section. David found it. It has been checked
against the page itself since.

**What this repository holds of WaniKani's.** Only the test fixture
(`tests/fixture_subjects.py`), and the format fixture generated from it: about 150 subjects'
ids, levels, characters, readings, meanings, parts of speech and id graphs. There is no prose:
no mnemonic, hint, explanation or context sentence. `python3 -m terrain check-repo` compares
every file here against all of the cache's prose, and the tests run it. The fork's test
fixtures hold the same kind of facts for the same purpose. **Whether even these facts may sit
in a public repository is David's call before this repository is pushed anywhere public.**
`tests/fixture_sources.py` also holds short excerpts of JmdictFurigana and JMdict for the same
words (segmentation, and each word's forms, tags and cross-references: no glosses), with the
EDRDG's attribution in the file. `tests/fixture_wider.py` holds excerpts of the T3 datasets for
the fixture's kanji and words, cut to what the build reads (no definitions, meanings or
examples), with each one's attribution.

### Never read: the fork's visually-similar string

The cache carries two visually-similar lists per kanji. `visually_similar_kanji_ids` comes from
WaniKani's API, and T1 uses it: 2,112 pairs. `visually_similar_kanji`, a string of characters,
does not come from WaniKani. It is far larger (25,048 pairs among WaniKani's kanji, and 2,311
characters WaniKani does not teach) and shares only 1,685 pairs with WaniKani's list. **派/旅,
the link in David's first annotated review (TAXONOMY.md §11a), is only in the string:**
WaniKani's list for 派 names 脈 alone.

The fork fills the string from its bundled `visually-similar-kanji.json`, which
`similar_kanji/parser.go` builds from six JSON files copied from
[mwil/wanikani-userscripts](https://github.com/mwil/wanikani-userscripts). That repository
declares **GPL-3.0** (checked 2026-09-24). Where each of the six files came from, and on what
terms, was not stated on the pages checked. The decoder never reads the string: it would bring
unchecked, possibly GPL-3.0 data into every build.

The fork's own rung-1 `visually_similar` candidate source does read the string. That is a
question for the fork, not for this build.

### English Wiktionary's verb pairs

| | |
|---|---|
| Read from | The Japanese entries that use `{{ja-vp}}` (695 pages), pinned by revision id in `sources.lock.json`. `fetch` downloads exactly those revisions, which MediaWiki never changes: fetched twice on 2026-09-24, byte-identical. `python3 -m terrain update-wiktionary` moves the pin to the current revisions |
| Terms | CC BY-SA 4.0 (the footer of every Wiktionary page; checked 2026-09-24) |
| Redistributable | Yes, with attribution and share-alike; the terrain file stays private anyway |

`{{ja-vp|transitive|intransitive|kana|kana}}` is Wiktionary's template for a Japanese verb pair.
It is the only open source found that names transitivity partners. JMdict tags each sense
transitive (`vt`) or intransitive (`vi`), but its cross-references link only 3 of the 184 pairs
the stem rule and the list find (checked 2026-09-24, jmdict-simplified 3.6.2+20260921173324).
Wiktionary names 145 pairs of WaniKani words and agrees with 140 of the terrain's 184, never
with the roles reversed. It also brings five pairs that nothing else found (FORMAT.md,
`transitivity_pair`).

### JMdict and JmdictFurigana (T2)

| | |
|---|---|
| Read from | [jmdict-simplified](https://github.com/scriptin/jmdict-simplified)'s JSON of JMdict, release 3.6.2+20260921173324, and [JmdictFurigana](https://github.com/Doublevil/JmdictFurigana) release 2.3.1+2026-08-25, both pinned by sha256 in `sources.lock.json` |
| Used for | the reading alignment: JmdictFurigana's segmentation, and JMdict's `gikun` and `ateji` tags. The two releases come from JMdict snapshots a month apart; a word JMdict has changed since JmdictFurigana's release can fail to align, which the file reports. T3 reads JMdict's cross-references, and T4a each sense's English glosses (`dictionary_meaning`) |
| Terms | CC BY-SA 4.0 (the EDRDG licence). jmdict-simplified's README distributes its derived files under the same licence; JmdictFurigana's README says its data is under JMdict's licence, and its code is MIT. Both checked 2026-09-24 against the READMEs themselves |
| Redistributable | Yes, with the EDRDG's attribution and share-alike; the terrain file stays private anyway |

### This repository's reviewed list

`curated/transitivity.json` lists the transitivity pairs that no rule over WaniKani's readings
can find (出す/出る, 入れる/入る, 消す/消える). It was written for this repository and is ours. It
names WaniKani subjects by id, and the builder checks every entry against WaniKani's data at
each build. Source key `curated`; its `sha256` is of the list's content.

### KANJIDIC2 (T3)

| | |
|---|---|
| Read from | jmdict-simplified's JSON of KANJIDIC2, release 3.6.2+20260921173324 (KANJIDIC2 database 2026-264), pinned by sha256 |
| Used for | `kanji_info`: each kanji's grade, stroke count, newspaper frequency rank, old JLPT level and classical radical; and (T4a) its English meanings, in `dictionary_meaning` |
| Terms | CC BY-SA 4.0, the EDRDG licence ([its page](https://www.edrdg.org/edrdg/licence.html)), as for JMdict. Checked 2026-09-24 |
| Redistributable | Yes, with the EDRDG's attribution and share-alike |

What the EDRDG licence asks of a derived dataset: acknowledge the EDRDG and the files in its
documentation; in an app, show that on a screen of its own, such as About, and not only at
startup; link to the project's pages; claim no copyright in their material. **Apps built on
the data must keep refreshing it from the latest versions.** KANJIDIC2's readings were measured
for T2 and not used (FORMAT.md).

### Japanese WordNet (T3)

| | |
|---|---|
| Read from | [wnja](https://github.com/bond-lab/wnja) 2.0 (released 2026-05-24), `wnja-2.0.xml`, WN-LMF, pinned by sha256. Its authors replaced that file under the same name on 2026-10-23; the pin moved to the new one on 2026-12-23 (kept as `wnja-2.0-20261023.xml`), which adds and removes no relation and changes the evidence of 935 `near_synonym` ones. If a download stops matching its pin again, check what changed, clear its `sha256` in `sources.lock.json`, then `python3 -m terrain fetch --pin`. This record named 1.1 before T3; 2.0 is the current release, and gives every entry its readings in kana |
| Used for | `near_synonym` and `antonym` between WaniKani words, and `same_word` |
| Terms | The Japanese WordNet licence. The repository's LICENSE points to `docs/license.txt`, [the same NICT text](https://bond-lab.github.io/wnja/license.txt) as 1.1's, copyright NICT (2009–2011) and Francis Bond and Takayuki Kuribayashi (2012–2024): use, copy, modify and distribute for any purpose, without fee, with the copyright notice and disclaimer on every copy, modified or not, even for internal use; NICT's name not used in advertising or publicity. The LMF file's own `license` attribute says `wordnet`. Checked 2026-09-24 |
| Redistributable | Yes, with the notice and disclaimer |

### Kanjium (T3)

| | |
|---|---|
| Read from | [mifunetoshiro/kanjium](https://github.com/mifunetoshiro/kanjium) at commit 8a0cdaa (2024-06-16), five files each pinned by sha256: `lookalikes.txt`, `synonyms.txt`, `antonyms.txt`, `kanjidict.txt` (its phonetic column only) and `phonetics.txt` |
| Used for | `shape_neighbour` (its groups of look-alikes), `near_synonym` and `antonym` between kanji, `phonetic_series` and `kanji_info.phonetic` |
| Terms | CC BY-SA 4.0 for everything in the package: its README and LICENSE.txt, checked 2026-09-24. GitHub shows the licence as "Other" only because LICENSE.txt is the licence's legal code. The README asks that only its own additions and changes be attributed to it, for example: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." Most of its data comes from the EDRDG's files, under their licence |
| Redistributable | Yes, with attribution and share-alike |

### Yencken's kanji confusion dataset (T3)

| | |
|---|---|
| Read from | [lars.yencken.org/datasets/kanji-confusion](https://lars.yencken.org/datasets/kanji-confusion/): `jyouyou__strokeEditDistance.csv`, `jyouyou__yehAndLiRadical.csv` and `flashcards.csv`, each pinned by sha256 |
| Used for | `shape_neighbour` |
| Terms | CC BY 3.0 Unported, for every dataset on the page (the page itself, checked 2026-09-24 and 2026-12-24). Cite Yencken, L. (2010), *Orthographic support for passing the reading hurdle in Japanese*, PhD thesis, University of Melbourne; for a web site, a reference and link on its About page is enough |
| Redistributable | Yes, with the citation. **The flashcard pairs are White Rabbit Press's**, chosen for commercial cards it no longer publishes and recorded by Yencken. The page puts them under the same licence and sets no other terms (checked 2026-12-24) |

The fork's GPL-3.0 `similar_kanji` data has lists named for the same two measures
(`stroke_edit_dist.json`, `yl_radical.json`), five times the size of these; where they came
from is not stated (above). These are the measures' own author's sets, under stated terms. They
include 派/旅, which WaniKani's list lacks (TAXONOMY.md §11a).

### kanjidist (T3)

| | |
|---|---|
| Read from | [lennart-finke/kanjidist-visualiser](https://github.com/lennart-finke/kanjidist-visualiser), `data/dkanjistat.json` at commit 3819425 (2024-05-27), pinned by sha256 |
| Used for | `shape_neighbour`: Finke and Schuhmacher's optimal-transport distance ([arXiv:2304.02493](https://arxiv.org/abs/2304.02493)), which compares the kanji's component structure as KanjiVG draws it |
| Terms | The repository's LICENSE is MIT. But commit a4ad1e1 (2024-05-25) changed its site's footer from "The website content is licensed under MIT" to "The website code is licensed under MIT", and added that the transport distances are computed from KanjiVG, CC BY-SA 3.0. So the data is treated as CC BY-SA 3.0, KanjiVG's, as well. Checked 2026-09-24 against the commit itself |
| Redistributable | Yes, with KanjiVG's attribution and share-alike |

**A note for Sumi.** Sumi's `tools/build-catalogue.py` records kanjidist's data as MIT. By
kanjidist's own footer the distances are an adaptation of KanjiVG, so KanjiVG's CC BY-SA 3.0
applies to them too. That matters only if Sumi's catalogue is ever published.

### This repository's list of look-alike parts (T6)

`curated/look_alike_parts.json` lists 20 pairs of kanji parts that are known to be confused and
that no whole-character source compares, because at least one of each pair is not a kanji (氵 and
冫, 礻 and 衤, 疒 and 广...). It was written for this repository, and is ours: the notes describe
the shapes in our own words, and the parts are named as KanjiVG spells them. The builder checks
every entry against WaniKani's kanji and KanjiVG at each build. Source key `curated_parts`; its
`sha256` is of the list's content.

### KanjiVG (T6 and T6.1, and in T3 through kanjidist)

| | |
|---|---|
| Read from | [KanjiVG](https://kanjivg.tagaini.net)'s release r20260714 (2026-07-14), `kanjivg-20260714.xml.gz` from [its GitHub releases](https://github.com/KanjiVG/kanjivg/releases), pinned by sha256 (source key `kanjivg`). Sumi's copy is the release before, r20250816 |
| Used for | T6: each WaniKani kanji's tree of elements, their positions and their strokes (`layout`, `layout_element`, `same_slot_part`, `similar_slot_part`). T6.1: **each stroke's drawing itself** (`stroke`: its path as KanjiVG gives it, and the path flattened to points), so the sink can draw the model under a writing and measure each part. T3 also uses it through kanjidist, whose transport distances are computed from it |
| Terms | CC BY-SA 3.0, copyright Ulrich Apel: its README and COPYING, checked 2026-09-24; the file's own header, checked 2026-09-28, says the same, and asks users to "attribute the work by stating your use of KanjiVG in your own copyright header and linking to KanjiVG's website" |
| Redistributable | Yes, with that attribution and share-alike; the terrain file stays private anyway |

`tests/fixture_kanjivg.py` holds an excerpt, the trees of the fixture's kanji and of BRIEF.md
T6's examples with every stroke's drawing taken out, with KanjiVG's notice.
`tests/fixture_kanjivg_strokes.py` holds the drawings of five of the fixture's kanji (二三上人大),
with the same notice.

**Attribution, since T6.1 puts KanjiVG's drawings in the file.** The `stroke` table is KanjiVG's work,
adapted (each path flattened to points as well), under CC BY-SA 3.0: KanjiVG, copyright (C)
2009-2013 Ulrich Apel, https://kanjivg.tagaini.net. The manifest's `sources` carries the record, and
anything that shows the drawings (the sink's writing page) says so where it shows them.

Its own phonetic marks (`kvg:phon`, on 1,256 of WaniKani's kanji) were compared with Kanjium's
phonetic column, and not used. Where both give one, they agree on 592 of 786 kanji, and
KanjiVG names parts ("倍right", "育V1") rather than characters. Its stroke counts repeat
KANJIDIC2's.

### The meaning vectors (T4a)

| | |
|---|---|
| Made by | `neural/.venv/bin/python -m neural embed qwen3-embedding-0.6b-instruct` (neural/README.md): Qwen3-Embedding-0.6B, given an instruction, the configuration the benchmark chose (neural/BENCHMARK.md), over every distinct meaning in the answer lists (of the fork's cache, or of the API's, T5), normalized by the meaning rule. Later runs embed only the strings the pinned file lacks. The build never runs a model; it reads this file |
| Pinned | in `made.lock.json` as a `model_output`, by sha256, with the command that made it. `fetch` cannot download it; a missing one is made again, and `python -m neural verify` checks a remade file against the pinned one, bit for bit |
| Terms | Derived from WaniKani's meanings, so private, like the terrain file. The model's own terms are the next record's |
| Redistributable | **No** |

### The embedding models (T4a, through neural/)

`neural/models.json` pins each to a repository revision and the sha256 of every file it reads.
None of the four repositories has a LICENSE file: each declares its licence in its model
card's metadata, read at the pinned revision on 2026-09-25. The benchmark compared all four
(neural/BENCHMARK.md); the one the vectors come from is named in the lock and in the file's
`embedding_model` table.

| Model | Revision | Licence |
|---|---|---|
| [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | 5c38ec7c405e | MIT |
| [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | 1110a243fdf4 | Apache 2.0 |
| [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | 5617a9f61b02 | MIT |
| [Qwen/Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B), as [onnx-community's ONNX export](https://huggingface.co/onnx-community/Qwen3-Embedding-0.6B-ONNX) | 97b0c614be4d; the export c25a394dd583 | Apache 2.0, the base model's. The export's card declares no licence and names the base model; a conversion of its weights is under its licence |

Apache 2.0 and MIT both allow this use, and any redistribution of the weights would carry their
notices; the weights stay in `sources/models/` (gitignored) and are never committed. They were
downloaded from Hugging Face at those revisions and checked against the sha256 in
`models.json`.

### The atlas (T7)

| | |
|---|---|
| Made by | `atlas/.venv/bin/python -m atlas cut <terrain file>` (atlas/README.md), once, from a built terrain file: its subjects, their primary meanings' vectors and its relations. No other input. It is cut again only deliberately; every build in between places new subjects into it |
| Pinned | in `made.lock.json` as `atlas` (kind `made`), by sha256, with the command that made it and the terrain file it was cut from. `fetch` cannot download it; `python -m atlas verify` cuts it again from that terrain file and compares, table by table and byte by byte |
| Libraries | NumPy 2.5.3, SciPy 1.18.1, scikit-learn 1.9.1, NetworkX 3.7 (with threadpoolctl and joblib): BSD-3-Clause, read from each installed package's metadata and licence file on 2026-09-28; NumPy's and SciPy's wheels also bundle code under other permissive licences (0BSD, MIT, Zlib, CC0). Installed from PyPI into `atlas/.venv` (gitignored), never redistributed |
| Terms | Derived from WaniKani's subjects by way of the terrain file, so private, like the terrain file. Its region names are WaniKani's English words, counted |
| Redistributable | **No** |

## Checked and not used

| Source | Why not |
|---|---|
| Yencken's similarity judgements, pooled experiment and Kanji Tester logs (CC BY 3.0) | The judgements rate pairs drawn mostly at random, to test measures against: only 16 pairs have a mean of 2.5 or more from three or more raters. The pooled experiment (312 choices) re-tests the flashcard pairs. The Kanji Tester logs are learners choosing among distractors that Yencken's own measures made |
| Kanjium's word frequency lists (`raw/wikipedia_freq.txt`, `raw/novels_freq.txt`) | Kanjium names their origins: a Japanese Wikipedia word list from shang.kapsi.fi, and a forum post of counts over 5,000 novels. Neither states its terms, and the novels list is mis-tokenised (要る and 板 near the top are いる and いた). So there is no word frequency yet (FORMAT.md) |
| Kanjium's `homonyms.txt` | Kanji that share a kun reading, with pitch accent. T1's `shared_reading` and T3's `same_word` hold the pairs WaniKani teaches |
| kanjidist's stroke edit and radical lists | Pair for pair the same as Yencken's two sets |
| The fork's `similar_kanji/*.json` | GPL-3.0 upstream; per-file origins unknown (above). GPL-3.0 binds only on distribution, so a private build could use it once each file's origin is known, which is the brief's condition. Yencken's sets cover two of its measures under stated terms |

**Before anything is published:** a file combining WaniKani data with any of these stays
private anyway, because of WaniKani. The share-alike and attribution duties above bind when a
WaniKani-free variant is published: the EDRDG's (JMdict, JmdictFurigana, KANJIDIC2),
Kanjium's (CC BY-SA 4.0), KanjiVG's, directly and through kanjidist (CC BY-SA 3.0), Wiktionary's (CC BY-SA
4.0), Yencken's (CC BY 3.0) and the Japanese WordNet notice. Write them down then (BRIEF.md §4).
