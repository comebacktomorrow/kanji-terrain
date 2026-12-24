# The benchmark's result

Run 2026-09-25 by `python -m neural benchmark`, to the protocol in neural/README.md. Terrain file `v1-4292c6d63167`; JMdict 3.6.2+20260921173324; seed 20260925.

Sets: `near` 3,000 pairs, `far` 3,000 pairs, `same_subject` 3,000 pairs, `antonym` 1,389 pairs, `typo` 1,000 pairs (29,824 near pairs and 91,536 same-subject pairs to draw from).

| Configuration | Size | near/far AUC | same-subject/far AUC | typos ≥ near median | antonyms ≥ near median | s per string |
|---|---|---|---|---|---|---|
| `bge-small-en-v1.5` | 33M | 0.8509 | 0.8957 | 0.352 | 0.315 | 0.002 |
| `all-minilm-l6-v2` | 23M | 0.8454 | 0.8708 | 0.403 | 0.410 | 0.001 |
| `bge-m3` | 567M | 0.8394 | 0.8901 | 0.655 | 0.229 | 0.015 |
| `qwen3-embedding-0.6b` | 596M | 0.8982 | 0.8903 | 0.742 | 0.251 | 0.022 |
| `qwen3-embedding-0.6b-instruct` | 596M | 0.9466 | 0.9537 | 0.580 | 0.045 | 0.089 |

**Chosen by the rule: `qwen3-embedding-0.6b-instruct`.**

Cosine quantiles (5, 25, 50, 75, 95%) per set:

| Configuration | near | far | same_subject | antonym | typo |
|---|---|---|---|---|---|
| `bge-small-en-v1.5` | 0.56 0.64 0.70 0.78 0.88 | 0.47 0.53 0.57 0.63 0.71 | 0.57 0.67 0.75 0.83 0.94 | 0.52 0.60 0.66 0.72 0.80 | 0.51 0.58 0.64 0.76 0.89 |
| `all-minilm-l6-v2` | 0.20 0.31 0.42 0.54 0.74 | 0.08 0.16 0.22 0.30 0.44 | 0.19 0.34 0.48 0.65 0.89 | 0.18 0.29 0.38 0.49 0.69 | 0.18 0.26 0.35 0.57 0.84 |
| `bge-m3` | 0.48 0.59 0.68 0.77 0.88 | 0.41 0.46 0.51 0.59 0.69 | 0.51 0.63 0.73 0.83 0.93 | 0.47 0.53 0.60 0.68 0.77 | 0.53 0.64 0.73 0.83 0.94 |
| `qwen3-embedding-0.6b` | 0.60 0.68 0.73 0.79 0.88 | 0.50 0.56 0.61 0.65 0.70 | 0.59 0.68 0.75 0.83 0.93 | 0.58 0.64 0.69 0.73 0.82 | 0.65 0.73 0.81 0.87 0.94 |
| `qwen3-embedding-0.6b-instruct` | 0.45 0.58 0.68 0.78 0.90 | 0.28 0.35 0.40 0.46 0.57 | 0.46 0.60 0.72 0.83 0.95 | 0.34 0.42 0.49 0.56 0.67 | 0.45 0.58 0.73 0.88 0.96 |
