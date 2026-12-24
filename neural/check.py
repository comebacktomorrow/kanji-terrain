"""Positive controls: does this pipeline (tokeniser, ONNX graph, pooling, scaling) reproduce each
model's own reference? A configuration that fails is not benchmarked.

- The two small English models against sentence-transformers running the same repository at
  the same revision in PyTorch: every string's vector within cosine 0.9999.
- Qwen3-Embedding and BGE-M3 against the worked example on their model cards, whose scores
  were printed by their authors' reference code (Qwen's to four decimals of 0.7646; BGE-M3's
  from half-precision weights, so within 0.003).
- BGE-M3's graph also outputs its own pooled vector: it must equal the CLS pooling here.
- EmbeddingGemma 2 against sentence-transformers running Google's own repository (the base
  model, not the ONNX export) at its pinned revision, text encoder only, with the
  configuration's prefix: every string within cosine 0.9999. Its graph's own pooled vector must
  also equal the mean pooling here (and the cut to fewer dimensions, the same cut of it).

torch and sentence-transformers are needed only here (neural/requirements-check.txt).
"""

import numpy as np

from . import models
from .embedder import Embedder

GENERIC = ["to go up", "raise", "to raise", "the quick brown fox", "approximately", "a",
           "caterpillar", "left side", "to be born", "one hundred", "sunflower", "thing",
           "to lower something", "extremely", "o clock", "t shirt", "aproximately"]

QWEN_TASK = "Given a web search query, retrieve relevant passages that answer the query"
QWEN_CARD = {
    "texts": [f"Instruct: {QWEN_TASK}\nQuery:What is the capital of China?",
              f"Instruct: {QWEN_TASK}\nQuery:Explain gravity",
              "The capital of China is Beijing.",
              "Gravity is a force that attracts two bodies towards each other. It gives weight to "
              "physical objects and is responsible for the movement of planets around the sun."],
    "scores": [[0.7645568251609802, 0.14142508804798126],
               [0.13549736142158508, 0.5999549627304077]],
    "tolerance": 0.001,
}
M3_CARD = {
    "texts": ["What is BGE M3?", "Defination of BM25",
              "BGE M3 is an embedding model supporting dense retrieval, lexical matching and "
              "multi-vector interaction.",
              "BM25 is a bag-of-words retrieval function that ranks a set of documents based on "
              "the query terms appearing in each document"],
    "scores": [[0.6265, 0.3477], [0.3499, 0.678]],
    "tolerance": 0.003,
}


def _raw(embedder, text):
    """Embed without the configuration's prefix: the cards' texts carry their own."""
    prefix = embedder.config["prefix"]
    embedder.config = dict(embedder.config, prefix="")
    try:
        return embedder.embed(text)
    finally:
        embedder.config = dict(embedder.config, prefix=prefix)


def _card(embedder, card):
    v = np.stack([_raw(embedder, t) for t in card["texts"]])
    scores = v[:2] @ v[2:].T
    worst = float(np.abs(scores - np.array(card["scores"])).max())
    return worst <= card["tolerance"], f"card example: largest difference {worst:.5f} " \
                                       f"(allowed {card['tolerance']}); scores {scores.round(4).tolist()}"


def _against_sentence_transformers(embedder, texts, base=False):
    from sentence_transformers import SentenceTransformer
    source = embedder.model["base_model"] if base else embedder.model
    options = {}
    if base:
        # The text encoder alone, in float32 (the card: never float16).
        import torch
        options = {"config_kwargs": {"vision_config": None, "audio_config": None},
                   "model_kwargs": {"torch_dtype": torch.float32}}
    reference = SentenceTransformer(source["repo"], revision=source["revision"], device="cpu",
                                    **options)
    theirs = reference.encode([embedder.config["prefix"] + t for t in texts],
                              normalize_embeddings=True, batch_size=1, convert_to_numpy=True,
                              truncate_dim=embedder.dimensions)
    ours = np.stack([embedder.embed(t) for t in texts])
    worst = float((theirs * ours).sum(axis=1).min())
    return worst >= 0.9999, f"{len(texts)} strings against sentence-transformers " \
                            f"{source['repo']} {source['revision'][:12]}: lowest cosine " \
                            f"{worst:.7f}"


def _graph_pooling(embedder, texts):
    worst = 1.0
    for t in texts:
        out = embedder.session.run(["sentence_embedding"], embedder.feeds(t))[0][0]
        out = out[:embedder.dimensions]
        out = out / np.linalg.norm(out)
        worst = min(worst, float(out @ embedder.embed(t)))
    return worst >= 0.9999, f"graph's own pooled vector against " \
                            f"{embedder.model['pooling']} pooling: lowest cosine " \
                            f"{worst:.7f}"


def check(config_key, sample=(), log=print):
    """Run the controls for one configuration; return True if all pass."""
    embedder = Embedder(config_key)
    texts = list(GENERIC) + list(sample)
    model = embedder.config["model"]
    if model == "qwen3-embedding-0.6b":
        results = [_card(embedder, QWEN_CARD)]
    elif model == "bge-m3":
        results = [_card(embedder, M3_CARD), _graph_pooling(embedder, texts)]
    elif model == "embeddinggemma-2":
        results = [_against_sentence_transformers(embedder, texts, base=True),
                   _graph_pooling(embedder, texts)]
    else:
        results = [_against_sentence_transformers(embedder, texts)]
    for ok, message in results:
        log(f"{config_key}: {'PASS' if ok else 'FAIL'} {message}")
    return all(ok for ok, _ in results)
