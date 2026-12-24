"""One configuration's embedding of one string: tokenise, run the ONNX graph on the CPU, pool,
scale to unit length.

Every string is embedded on its own (a batch of one, no padding), so a string's vector depends
on the string alone and not on what else was in its batch: embedding "region" later, anywhere
with the same recipe, repeats the computation that made the published vector. Threads are
fixed in the recipe too. The recipe (Embedder.recipe) records everything that decides the
numbers; the vectors file carries it.
"""

import platform

import numpy as np
import onnxruntime as ort
import tokenizers

from . import models

THREADS = 4


class Embedder:
    def __init__(self, config_key, spec=None, threads=THREADS, directory=models.DIR):
        spec = spec or models.load()
        self.config_key = config_key
        self.config, self.model = models.configuration(config_key, spec)
        root = models.require(self.config["model"], spec, directory)
        self.tokenizer = tokenizers.Tokenizer.from_file(str(root / self.model["tokenizer"]))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(self.model["max_tokens"])
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(root / self.model["onnx"]), options,
                                            providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.session.get_inputs()]
        # A decoder exported for generation (the Qwen3 export) also takes a key/value cache:
        # an embedding is one forward pass with an empty one.
        self.cache = {i.name: [1 if d == "batch_size" else 0 if not isinstance(d, int) else d
                               for d in i.shape]
                      for i in self.session.get_inputs() if i.name.startswith("past_key_values")}
        # A multimodal graph (EmbeddingGemma 2's) also takes image, video and audio features:
        # text alone is a pass with none of each.
        self.media = {i.name: [0, i.shape[1]] for i in self.session.get_inputs()
                      if i.name.endswith("_features")}
        outputs = [o.name for o in self.session.get_outputs()]
        self.output = next(o for o in ("last_hidden_state", "token_embeddings") if o in outputs)
        self.threads = threads
        # A Matryoshka-trained model's vector may be cut to its leading dimensions (the
        # configuration's `dimensions`), then scaled to unit length again.
        self.dimensions = self.config.get("dimensions", self.model["dimensions"])
        self.truncated = self.dimensions != self.model["dimensions"]

    @property
    def recipe(self):
        """Everything that decides the numbers, as the vectors file records it, and nothing
        else: a licence re-checked or a name reworded must not make a new vectors file."""
        return {
            "configuration": self.config_key,
            "model": self.config["model"],
            "repo": self.model["repo"],
            "revision": self.model["revision"],
            "base_model": self.model.get("base_model"),
            "files": dict(sorted(self.model["files"].items())),
            "prefix": self.config["prefix"],
            "tokenizer": self.model["tokenizer"],
            "max_tokens": self.model["max_tokens"],
            "graph": self.model["onnx"],
            "graph_inputs": [i for i in self.inputs if i not in self.cache and i not in self.media],
            "empty_cache": bool(self.cache),
            **({"empty_media": sorted(self.media)} if self.media else {}),
            "graph_output": self.output,
            "pooling": self.model["pooling"],
            "unit_length": True,
            "dimensions": self.dimensions,
            **({"truncated_from": self.model["dimensions"]} if self.truncated else {}),
            "dtype": "float32, little-endian",
            "batch": 1,
            "runtime": {"onnxruntime": ort.__version__, "tokenizers": tokenizers.__version__,
                        "numpy": np.__version__, "python": platform.python_version(),
                        "provider": "CPUExecutionProvider", "intra_op_threads": self.threads,
                        "machine": f"{platform.system()} {platform.machine()}"},
        }

    def feeds(self, text):
        encoding = self.tokenizer.encode(self.config["prefix"] + text)
        ids = np.array([encoding.ids], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": np.ones_like(ids)}
        if "token_type_ids" in self.inputs:
            feeds["token_type_ids"] = np.zeros_like(ids)
        if "position_ids" in self.inputs:
            feeds["position_ids"] = np.arange(ids.shape[1], dtype=np.int64)[None, :]
        for name, shape in self.cache.items():
            feeds[name] = np.zeros(shape, dtype=np.float32)
        for name, shape in self.media.items():
            feeds[name] = np.zeros(shape, dtype=np.float32)
        missing = set(self.inputs) - set(feeds)
        if missing:
            raise models.ModelError(f"{self.config_key}: the graph wants inputs {sorted(missing)}")
        return feeds

    def embed(self, text):
        """The unit-length float32 vector of one string."""
        hidden = self.session.run([self.output], self.feeds(text))[0][0]
        pooling = self.model["pooling"]
        if pooling == "cls":
            vector = hidden[0]
        elif pooling == "mean":
            vector = hidden.mean(axis=0)
        elif pooling == "last_token":
            vector = hidden[-1]
        else:
            raise models.ModelError(f"unknown pooling {pooling}")
        vector = vector.astype(np.float32)[:self.dimensions]
        return vector / np.float32(np.linalg.norm(vector))

    def embed_all(self, texts, log=None, every=2000):
        out = np.empty((len(texts), self.dimensions), dtype=np.float32)
        for i, text in enumerate(texts):
            out[i] = self.embed(text)
            if log and (i + 1) % every == 0:
                log(f"  {self.config_key}: {i + 1} of {len(texts)}")
        return out
