# Design notes

Why the terrain is built the way it is. [FORMAT.md](FORMAT.md) says what is in the file, and
[SOURCES.md](SOURCES.md) where the data comes from.

## Principles

- **Links say why, not how much.** Each link type is one reason two items might be confused: a shared
  part, a shared reading, a near meaning. There is no overall "confusability" score. Whether a reason
  matters is a question about a learner's answers, and this file holds none.
- **Every source keeps its own voice.** Where several sources find the same link, one row lists them all in
  `found_by`, each with its own measurements. Measurements are kept as the source gives them, and never
  combined.
- **Report, don't guess.** A dictionary cross-reference that fits several entries is left out and counted.
  A word reading that can't be divided among its kanji is recorded as unaligned.
- **The same inputs give the same file.** That makes a build checkable, and makes "what changed?" a question
  with an exact answer.
- **Additions don't break readers.** New tables, link types and evidence keys can appear at any time, and a
  reader ignores what it doesn't know. The format number changes only when something existing changes
  meaning or goes away.

## WaniKani's data

- **The API is the input.** Building from Tsurukame's local cache still works and the tests use it, but that
  cache lacks four parts of speech WaniKani gives, so its result differs slightly.
- **The cache keeps only what the build reads.** Mnemonics, hints and context sentences are cut before
  anything is written to disk.
- **Subscriptions are respected.** Items above an account's level are never fetched. If a subscription
  changes, everything is fetched again, so nothing above the new line stays behind.
- **Hidden items are left out**, but fetched, because that is how a newly hidden one is noticed.
- **WaniKani's list of similar kanji is used, and Tsurukame's isn't.** The one Tsurukame ships is GPL-3.0 and
  its files' origins aren't all stated.

## Meanings

- **Answers are compared the way Tsurukame compares them**, typo tolerance included. A link can then say
  whether the app would accept one item's answer for another.
- **Blocked answers that are really typo guards are marked, not dropped.** WaniKani blocks some answers
  because they are a near misspelling, and others because people confuse the two items. Many are both.
- **The language model was chosen by a test set up beforehand**, on dictionary data, with no learner's
  answers in it. Qwen3-Embedding-0.6B with an instruction won clearly, at the cost of a large file
  ([neural/README.md](../neural/README.md)).
- **The model runs outside the build**, on the CPU, one string at a time. That is slower, but gives the same
  numbers whatever else is being measured.
- **A near meaning is a fact about WaniKani's English, not about Japanese.** `close_meaning` therefore sits
  with the answer lists, apart from the dictionary's synonyms and opposites.

## Readings

- **A word's reading is divided by looking it up, never by splitting it.** JmdictFurigana has the division
  for nearly every word. The few it lacks are left unaligned.
- **Sound changes are explained from WaniKani's own readings of each kanji.** KANJIDIC2 lists many changed
  forms as readings in their own right, which would hide the change.
- **Transitive and intransitive pairs come from a rule, Wiktionary and a short reviewed list**
  (`curated/transitivity.json`). The list holds the few real pairs whose kanji reading changes. Loosening the
  rule enough to find them brought in more wrong pairs than right ones.

## Shapes

- **Published similarity lists are kept whole**, with their ranks and distances. Far down a list the kanji
  don't look alike at all, so a reader chooses its own cut-off.
- **"The same part in the same place" needs a known place.** KanjiVG doesn't give every part a position. A
  part without one, or inside something without one, doesn't count.
- **Look-alike parts that aren't kanji come from a reviewed list** of 20 pairs, such as 氵 and 冫
  (`curated/look_alike_parts.json`). Each has an example that the build checks.

## Maps

- **Regions are never cut from the picture alone.** A flat map keeps near things near, but the distance
  between clusters means nothing. Regions are decided by the underlying meanings or links, and on two of the
  maps they must also touch on the page.
- **A level of regions has to earn its place.** Every region must be more alike inside than 95 of 100 random
  groups of the same size. The broad level of the shape map fails, so it isn't published.
- **A map stays put.** New items are placed near their closest relatives, and nothing else moves. Drawing a
  map again is always a person's decision.

## Left out

- **Word frequency**, because the free lists either don't state their terms or split words badly. Kanji
  frequency is KANJIDIC2's.
- **Items WaniKani doesn't teach.** They are counted in the build's manifest and otherwise ignored.
- **A map by sound.** The prototype was the weakest of the four.
