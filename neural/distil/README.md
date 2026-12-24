# A small meaning model for a phone

The model in [neural/](../README.md) is 2.4 GB, which is a lot for a phone. This folder trains a small one, about
65 MB, to give nearly the same results. It learns by copying the large model's answers.

**Most people don't need this.** A ready-made model trained only on JMdict, `bge-small-jmdict`, is on this
repository's [releases page](https://github.com/comebacktomorrow/kanji-terrain/releases), and the phone app downloads
it from there by itself.

A model trained on WaniKani's meanings, or on anyone's typed answers, is private. Everything made here goes to
`dist/`, which git ignores, and the scripts refuse to write anywhere git would pick up.

## How well it does

Each model labelled the same 685 wrong answers, typed by one learner. The table counts how often its label
matched the large model's. Only 40 of the answers need a model at all: the rest are settled by an exact match or a
likely typo.

| Model | Same label, of 685 | Of the 40 that need a model |
|---|---|---|
| none | 645 | 0 |
| `bge-small-v2`, trained on WaniKani, JMdict and typed answers (private) | 677 | 32 |
| `bge-small-jmdict`, trained on JMdict alone | 678 | 33 |

One answer's difference is noise, so the JMdict model is no worse. Adding WaniKani's meanings made no real
difference here.

## Train your own

You need an Apple silicon Mac, a few hours and about 10 GB of free space.

**This route hasn't been run from start to finish.** The published model was trained with these scripts, but on
strings picked out of a larger private set. Starting from JMdict alone has only been tested as far as step 1. It
should give a similar model, not an identical one.

1. **Collect the strings** from JMdict (about 243,000):

   ```sh
   python3 neural/distil/build.py --jmdict-only --no-typos --out dist/distil-jmdict
   ```

2. **Get the two models.** Download the large one's Core ML version,
   [NomaDamas/qwen3-embedding-0.6b-ane](https://huggingface.co/NomaDamas/qwen3-embedding-0.6b-ane), and the small
   one to train, [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5). Put the small one in
   `dist/distil/base/bge-small-en-v1.5`. Then install what the scripts need:

   ```sh
   neural/.venv/bin/python -m pip install -r neural/distil/requirements.txt
   ```

3. **Measure the strings with the large model.** `run` can be stopped and carried on. It takes about 18 ms a string
   on an M3 Max.

   ```sh
   for step in reference check run finish; do
     neural/.venv/bin/python neural/distil/teacher.py $step --out dist/distil-jmdict --port-b <the Core ML folder> || break
   done
   ```

   `check` compares 300 strings with the terrain's own model first, and stops if any differs.

4. **Train, convert and package.**

   ```sh
   neural/.venv/bin/python neural/distil/train.py --recipe bge-small-jmdict --data dist/distil-jmdict
   neural/.venv/bin/python neural/distil/coreml.py dist/distil/runs/bge-small-jmdict/epoch-10 \
       --data dist/distil-jmdict --out dist/distil/models/bge-small-jmdict --name bge-small-jmdict
   neural/.venv/bin/python neural/distil/package_model.py student dist/distil/models/bge-small-jmdict
   ```

To add your own data, give `build.py` a terrain file (`--terrain`) and a practice-sink snapshot (`--sink`) instead of
`--jmdict-only`. Keep the resulting model to yourself.

## How it is trained

- **The small model** is BGE small English v1.5 with one extra layer, which turns its 384 numbers into the large
  model's 1,024. It reads at most 32 tokens.
- **What it learns from:** how far each vector is from the large model's, and whether strings in a batch sit as far
  apart as they do for the large model. `recipes.json` has the settings of each finished model.
- **What is held out:** 2% of the strings, to test on. If a sink is given, every answer in the 685 is kept out too,
  whatever its spacing or punctuation.
- **What didn't help:** training on made-up misspellings, and correcting spelling before measuring. What did was
  matching a likely typo to the learner's own items first, which the app does without a model.
- **Other models tried:** BGE base was three times the size and little better. EmbeddingGemma 2 was eight times the
  size and no better on these answers.

| File | What it is for |
|---|---|
| `build.py`, `teacher.py`, `train.py`, `student.py` | the steps above |
| `coreml.py`, `package_model.py` | the phone's version, its checksums and its self-test |
| `eval.py`, `corrector.py`, `applespell.swift` | scoring a model on a learner's answers |
| `frozen.py`, `frozen_embed.py` | an experiment that trained only the last layer |

## Credit

JMdict belongs to the [Electronic Dictionary Research and Development Group](https://www.edrdg.org) and is used
under its licence (CC BY-SA 4.0). BGE small is under the MIT licence. Qwen3-Embedding-0.6B and its Core ML version
are under Apache 2.0.
