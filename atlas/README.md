# The maps

This folder draws the **atlas**: three flat maps of every WaniKani item, each divided into named regions.
Only [practice-sink](https://github.com/comebacktomorrow/practice-sink)'s landscape page uses them.

| Map | What near means | Regions at each level |
|---|---|---|
| `meaning` | the English meanings are close | 24, 96, 320 |
| `shape` | the kanji share parts or look alike | 64, 260 |
| `graph` | any kind of link | 24, 96, 320 |

A map is drawn once, from a finished terrain build, and saved as an atlas file. Every build after that
copies it in, and adds new items without moving the rest.

## Draw the maps

From the repository's root, after a first build:

```sh
python3 -m venv atlas/.venv
atlas/.venv/bin/python -m pip install -r atlas/requirements.txt
atlas/.venv/bin/python -m atlas cut          # about 25 minutes, from the newest build in dist/
bin/build --api --token-file <your token>    # build again, with the maps in it
```

The other commands run the same way, with `atlas/.venv/bin/python`:

| Command | What it does |
|---|---|
| `python -m atlas cut [FILE]` | draw the maps from a build, and record them in `made.lock.json` |
| `python -m atlas cut FILE --out PATH` | the same, saved elsewhere and not recorded, for trying things |
| `python -m atlas verify` | draw them again and check the result is identical |
| `python -m atlas review [FILE]` | after a WaniKani update, say whether they need drawing again |
| `python -m atlas match OLD NEW` | which old region each new one came from |
| `python -m atlas sweep-levels FILE ...` | test how many regions each level can have |
| `python -m atlas sweep-gaps [FILE]` | test how far apart items must sit |

## How a map is drawn

1. **Place the items** with t-SNE, from their meaning vectors or from which items they link to. Items too
   close together are then pushed apart, so that no two share a point. Kana-only words have no shape links, so
   they sit in rows below the shape map.
2. **Cut the regions** from the same vectors or links, never from the picture. On `meaning` and `graph`, only
   groups that touch on the map may join, so each region is one piece. On `shape`, no layout gave regions that
   were both whole and alike inside, so some are in several pieces.
3. **Check each level.** It is kept only if it beats 200 random divisions, and every region is more alike
   inside than 95 of 100 random groups of its size. The broad level of `shape` fails, so it is missing.
4. **Name each region** after the three commonest words in its items' meanings.

It runs on one processor core on purpose. t-SNE gives a slightly different map with a different number of
threads.

## After a WaniKani update

- **A new item** goes beside its closest relatives. If they are scattered, it goes with the largest group of
  them that sit together.
- **An item whose meaning or links changed** keeps its place and is marked `stale`.
- **A hidden item** is left out, and its place stays empty.

`terrain diff` and `bin/build --api` print how far each map has drifted. A map is due for redrawing when more
than 2% of its items were placed in a region their relatives wouldn't have chosen. Nothing redraws itself.
Region numbers mean something only within one version of the atlas; `match` connects two versions.

The settings are constants in `cut.py`, and each map in the file carries its own in `atlas_map.recipe`. The
tables are described in [FORMAT.md](../docs/FORMAT.md), "The atlas".
