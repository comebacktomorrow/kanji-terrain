# Measuring meanings

This folder turns every English meaning WaniKani accepts into a **vector**, a list of 1,024 numbers, so that
meanings can be compared by how close they are. "Territory" and "region" come out close, and "wait" and
"samurai" far apart.

The model runs here, on your own computer, and never during a build. The build copies in the finished vectors
file, which is recorded in `made.lock.json` by its checksum.

You don't normally need any of this: `bin/build --api` sets it up and runs it for you.

| Command | What it does |
|---|---|
| `python -m neural fetch` | download the models listed in `models.json` and check every file |
| `python -m neural embed --api` | measure any meanings the vectors file lacks, and record the new file |
| `python -m neural verify FILE` | measure a sample again and compare, bit for bit |
| `python -m neural embed-strings CONFIG` | a JSON list of strings in, vectors out, for other programs |
| `python -m neural check` | compare each model with its authors' own results |
| `python -m neural benchmark --terrain FILE` | the test that chose the model |

Run them from the repository's root with `neural/.venv/bin/python`. To set that up by hand:

```sh
python3 -m venv neural/.venv
neural/.venv/bin/python -m pip install -r neural/requirements.txt
neural/.venv/bin/python -m pip install -r neural/requirements-check.txt   # only for `check`
```

## How a meaning becomes a vector

The model is Qwen3-Embedding-0.6B, given an instruction before each meaning:

```
Instruct: Given an English word or short phrase, retrieve English words and phrases that mean the same or nearly the same
Query:<the meaning>
```

It runs with ONNX Runtime on the CPU, one meaning at a time, so each result depends on that meaning and
nothing else. The same string gives the same bits on 1, 4 or 8 threads. That matters because another program
has to measure a typed answer in the same way to compare it. The vectors file and the terrain file both carry
the full recipe.

The first run measures about 22,750 meanings in about 35 minutes. An update measures only the new ones, which
takes seconds, and gives the same file as starting again.

## How the model was chosen

This protocol was written on 2026-09-25, before any model was scored.

It uses **reference data only**: JMdict's English, and WaniKani's own meanings and relations
as a built terrain file holds them. No learner's answer is read. Its job is to choose the
configuration, and to publish, for the chosen one, what its cosines look like on pairs whose
relation is known, so that a consumer can read a cosine.

**Strings.** Glosses of JMdict entries spelled like a WaniKani word (a vocabulary item's
characters, or a kana word's kana), plain glosses only (no `explanation`, `literal`,
`figurative` or `trademark` type), normalized by the meaning rule, and kept if they are one to
four words of letters: `^[a-z]+( [a-z]+){0,3}$`. WaniKani's meanings go through the same filter.
Every random choice uses one seed, 20260925, and every set is built in a fixed order, so the
sets are the same on every run.

**Sets.**
- `near`: two glosses of one JMdict sense (that sense's English for one Japanese word): every
  such pair, 3,000 drawn at random.
- `far`: for each near pair (x, y), x with a gloss drawn at random that shares no sense with x,
  and that is a verb ("to ...") exactly when y is.
- `same_subject`: two accepted meanings of one WaniKani subject: 3,000 drawn at random.
- `antonym`: the primary meanings of the two subjects of each `antonym` relation.
- `typo`: a single-word accepted meaning of six letters or more, and the same word with one
  inner letter deleted: 1,000 drawn at random.

**Measures**, per configuration: the AUC of `near` against `far` (the chance that a random near
pair scores above a random far pair), the AUC of `same_subject` against `far`, and each set's
cosine quantiles (5, 25, 50, 75, 95%). For typos, how often a typo scores at or above the median
near pair; for antonyms, how often an antonym pair does.

**The rule that chooses.** The configuration with the highest `near`/`far` AUC, except that the
smallest model within 0.01 of it is preferred: a consumer will run it on a CPU, one string at a
time, and 0.01 is about twice the AUC's standard error at 3,000 pairs a side. An equal AUC (to
three decimals) goes to the higher `same_subject`/`far` AUC. A configuration that fails `check`
is not scored.

The published calibration is the chosen configuration's quantiles. What counts as "near" for a
learner's answer is the consumer's decision, on its own data (practice-sink TAXONOMY.md M9,
M10); these numbers only say what the scale looks like.

## The result

**`qwen3-embedding-0.6b-instruct` won clearly** on 2026-09-25. [BENCHMARK.md](BENCHMARK.md) has the figures:

- It told near pairs from unrelated ones with an AUC of 0.947. The same model without the instruction scored
  0.898, and the three others 0.839 to 0.851.
- It kept opposites apart best. 4.5% of antonym pairs scored as high as a typical near pair, against 23 to 41%
  for the others.

**EmbeddingGemma 2** came out later and was tested the same way on 2026-10-09
(`benchmark-embeddinggemma-2.json`). With its own prompt it tied on near pairs (0.949), at half the size and six
times the speed, but let through about twice as many opposites (9.7%). It isn't used: it would mean new vectors
and new maps, and calling an opposite "near" is the costly mistake here.
