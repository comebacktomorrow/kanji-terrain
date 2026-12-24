# Kanji terrain

Kanji and words are easy to mix up when they look alike, sound alike or mean nearly the same thing.
This builds a map of those relationships for everything [WaniKani](https://www.wanikani.com) teaches,
and says why each pair is related.

You run it on your own computer, with your own WaniKani account. The result is one SQLite file that
other programs can read: a [Tsurukame fork](https://github.com/comebacktomorrow/tsurukame) that explains
wrong answers, and [practice-sink](https://github.com/comebacktomorrow/practice-sink), which draws the
maps. It holds nothing about any learner.

This is a personal project, not made or endorsed by WaniKani.

## What it does

Take four kanji that share 寺:

```mermaid
graph LR
  wait["待<br/>wait"] ---|"寺 on the right in both<br/>彳 and 亻 look alike"| samurai["侍<br/>samurai"]
  samurai ---|"寺 on the right in both<br/>both can be read じ, from 寺"| hold["持<br/>hold"]
  hold ---|"寺 on the right in both<br/>both can be read じ, from 寺"| time["時<br/>time"]
  wait ---|"寺 on the right in both<br/>different readings"| time
```

If you answer 待 with "samurai", the likely cause is the shape. If you mix up 持 and 時, the shape and
the sound could both be to blame. The file keeps each reason as a separate link, with its evidence and
where it came from, so a program can tell them apart.

It has 21 kinds of link, about 440,000 in all for a full WaniKani account:

| How two items are related | Examples of the links |
|---|---|
| **They look alike** | the same part in the same place, a look-alike part in the same place, near each other in published similarity lists |
| **They sound alike** | the same reading, readings a kana apart, the same sound-giving part |
| **They mean nearly the same** | a shared answer, near-synonyms, opposites, meanings a language model finds close |
| **They are built from each other** | a kanji and its parts, two words with the same kanji |
| **They are versions of one word** | verb pairs (transitive and intransitive), the same word in different kanji, a noun and its する verb |

It also holds:

- **how each word's reading divides among its kanji**, with the sound changes explained;
- **where every part and stroke sits** in each kanji;
- **three maps** of every item, by meaning, by shape and by all links together, each divided into named
  regions.

## How to use it

You need a Mac or Linux computer, Python 3.12 or later as `python3`, a WaniKani account and about 5 GB of
free space.

1. **Make a WaniKani token.** In WaniKani, go to Settings, then API Tokens. Generate one with every
   permission unticked, so it can only read. Save it in a file that only you can read:

   ```sh
   mkdir -p ~/.config/kanji-terrain
   nano ~/.config/kanji-terrain/wanikani-token      # paste the token, then save
   chmod 600 ~/.config/kanji-terrain/wanikani-token
   ```

2. **Build.**

   ```sh
   bin/build --api --token-file ~/.config/kanji-terrain/wanikani-token
   ```

   The first run downloads 71 MB of open dictionaries and a 2.4 GB public language model, then takes
   about 35 minutes to measure WaniKani's meanings. Later runs take a minute or two.

3. **Use the file.** It is `dist/terrain-v1-<digest>.sqlite`, about 230 MB. practice-sink turns it into the
   phone app's data file, or serves it from a sink; its README says how. To read it from your own program,
   start with [FORMAT.md](docs/FORMAT.md).

4. **Add the maps (optional).** Only the sink's landscape page needs them. Making them takes about 25
   minutes, and the next build includes them: see [atlas/README.md](atlas/README.md).

A free WaniKani account gets levels 1 to 3, and a paid one gets all 60.

**Keep what you build to yourself.** It is made from WaniKani's content, for your own study. Don't share
the file, or an app with it inside.

### Keeping it up to date

WaniKani changes its content about once a month. Run the same command again: it fetches only what changed,
then prints what is different from your last build.

| Command | What it does |
|---|---|
| `python3 -m terrain diff OLD.sqlite NEW.sqlite` | what changed between two builds |
| `python3 -m terrain dump FILE.sqlite` | a build as plain text |
| `python3 -m terrain fetch` | download the open datasets and check them |
| `python3 -m terrain update-wiktionary` | move Wiktionary's verb pairs to today's pages |
| `bin/test` | run the tests. Those that need a real WaniKani build are skipped without one |

## How it works

```
WaniKani's API ──▶ a private cache ─────┐
open dictionaries and kanji datasets ───┼──▶ terrain/ ──▶ dist/terrain-v1-….sqlite
meanings, measured by neural/ ──────────┤
maps, drawn by atlas/ ──────────────────┘
```

- **The build** (`terrain/`) uses only Python's standard library and never touches the network. The same
  inputs always give the same file, byte for byte, and the file's name changes only when an input does.
- **Meanings** (`neural/`) are measured once by a public model running on your computer, then stored. Each
  update measures only the new ones. [More](neural/README.md)
- **Maps** (`atlas/`) are drawn once from a finished build. New items are added to them without moving the
  rest. [More](atlas/README.md)
- **Every dataset is pinned** to an exact version and checksum in `sources.lock.json`. What you make
  yourself is recorded the same way in `made.lock.json`, which git ignores.
- **Your token** goes to WaniKani's API and nowhere else, and is never written down or printed. The cache
  leaves out mnemonics, hints and example sentences.

| To read about | See |
|---|---|
| every table and link type | [docs/FORMAT.md](docs/FORMAT.md) |
| why it is built this way | [docs/DESIGN.md](docs/DESIGN.md) |
| each dataset, its licence and what was left out | [docs/SOURCES.md](docs/SOURCES.md) |
| training a small meaning model for a phone | [neural/distil/README.md](neural/distil/README.md) |

**About the comments.** Code and docs mention phases such as T1 or T7, which are the order things were
built in, and private notes such as `BRIEF.md`. You don't need either to follow them.

## Contributing

Nothing of WaniKani's goes in this repository, tests included: no item ids, levels, meanings or links.
Test items are made up, with ids from 20010.

`.githooks/check-public.py` looks for private things in every commit before it is pushed. It needs a
private list to compare against; the file says how to set one up.

## Licence

The code is under the Apache License 2.0 ([LICENSE](LICENSE)), copyright 2026 comebacktomorrow. A file you
build isn't covered, because it is made from WaniKani's content. The datasets keep their own licences:

| Source | Terms | What it asks |
|---|---|---|
| WaniKani's subjects, from your own account | WaniKani's: fair use for your own study | no profit; respect your subscription (the build does); never redistribute a built file |
| JMdict, JmdictFurigana, KANJIDIC2 (the EDRDG's files) | CC BY-SA 4.0, the EDRDG licence | acknowledge the EDRDG and the files, on a screen of their own in an app; link to the project; share alike; keep refreshing from the latest versions |
| English Wiktionary's `{{ja-vp}}` pages | CC BY-SA 4.0 | attribution, share alike |
| Japanese WordNet 2.0 | the NICT licence | the copyright notice and disclaimer on every copy; NICT's name not used to promote |
| Kanjium | CC BY-SA 4.0 | attribute its own additions to it (its README's wording); share alike |
| Yencken's kanji confusion data | CC BY 3.0 | cite Yencken (2010), the PhD thesis; its flashcard pairs were chosen by White Rabbit Press, and the dataset's page releases them under the same licence |
| KanjiVG, directly and through kanjidist | CC BY-SA 3.0 (Ulrich Apel); kanjidist's code MIT | state the use of KanjiVG in your copyright header and link to kanjivg.tagaini.net; share alike |
| Qwen3-Embedding-0.6B, as onnx-community's ONNX export | Apache 2.0 | its notice with any copy of the weights (never committed here) |

Tests that quote a few lines of a dataset credit it in the file.
