"""The student: a small encoder, its pooling, a linear map to the teacher's 1,024 dimensions,
unit length. Saved as a directory: student.json (base, pooling, dims), model.safetensors (the
encoder and the projection), and the base model's tokenizer and config, so it loads without
the base directory."""

import json
import shutil
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

TEACHER_DIMS = 1024
TOKENIZER_FILES = ["tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
                   "vocab.txt", "config.json"]


def load_tokenizer(directory):
    import tokenizers
    t = tokenizers.Tokenizer.from_file(str(Path(directory) / "tokenizer.json"))
    t.no_padding()
    t.no_truncation()
    return t


def base_pooling(directory):
    cfg = Path(directory) / "1_Pooling" / "config.json"
    if cfg.exists():
        c = json.loads(cfg.read_text())
        return "cls" if c.get("pooling_mode_cls_token") else "mean"
    return "mean"


def is_gemma(directory):
    cfg = Path(directory) / "config.json"
    return cfg.exists() and json.loads(cfg.read_text()).get("model_type") == "embedding_gemma2"


class Student(nn.Module):
    """`prefix` is put before every string (EmbeddingGemma takes a task prompt; BGE none).
    For EmbeddingGemma only the text model is kept (its vision and audio towers are dropped)."""

    def __init__(self, base, pooling=None, dims=TEACHER_DIMS, config_only=False, dropout=None,
                 prefix="", freeze_token_table=False):
        super().__init__()
        from transformers import AutoConfig, AutoModel
        self.base = str(base)
        self.pooling = pooling or base_pooling(base)
        self.prefix = prefix
        self.gemma = is_gemma(base)
        if self.gemma:
            if config_only:
                self.encoder = AutoModel.from_config(AutoConfig.from_pretrained(base).text_config)
            else:
                self.encoder = AutoModel.from_pretrained(
                    base, use_safetensors=True, dtype=torch.float32).language_model
            hidden = self.encoder.config.embedding_dim
            if freeze_token_table:
                self.encoder.embed_tokens.weight.requires_grad_(False)
        else:
            if config_only:
                self.encoder = AutoModel.from_config(AutoConfig.from_pretrained(base))
            else:
                extra = {} if dropout is None else {"hidden_dropout_prob": dropout,
                                                    "attention_probs_dropout_prob": dropout}
                self.encoder = AutoModel.from_pretrained(base, use_safetensors=True, **extra)
            hidden = self.encoder.config.hidden_size
        self.proj = nn.Linear(hidden, dims)
        self.dims = dims

    def describe(self):
        return (f"{Path(self.base).name} ({self.pooling} pooling) -> {self.dims}"
                + (f", prefix {self.prefix!r}" if self.prefix else ""))

    def forward(self, input_ids, attention_mask):
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        if self.pooling == "cls":
            v = h[:, 0]
        else:
            m = attention_mask.unsqueeze(-1).to(h.dtype)
            v = (h * m).sum(1) / m.sum(1).clamp(min=1)
        return F.normalize(self.proj(v), dim=-1)

    def save(self, directory):
        from safetensors.torch import save_file
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        save_file({k: v.detach().cpu().contiguous() for k, v in self.state_dict().items()},
                  str(d / "model.safetensors"))
        for f in TOKENIZER_FILES:
            if (Path(self.base) / f).exists():
                shutil.copy(Path(self.base) / f, d / f)
        (d / "student.json").write_text(json.dumps(
            {"base": Path(self.base).name, "pooling": self.pooling, "dims": self.dims,
             "prefix": self.prefix, "unit_length": True}, indent=1))

    @classmethod
    def load(cls, directory, device="cpu"):
        from safetensors.torch import load_file
        d = Path(directory)
        meta = json.loads((d / "student.json").read_text())
        m = cls(d, pooling=meta["pooling"], dims=meta["dims"], config_only=True,
                prefix=meta.get("prefix", ""))
        m = m.float()  # a config can name bfloat16 (EmbeddingGemma's does); weights are float32
        m.load_state_dict(load_file(str(d / "model.safetensors")))
        return m.to(device).eval()


class Embedder:
    """One string at a time, as the phone would: `embed(text)` gives a unit float32 vector."""

    def __init__(self, directory, device="cpu", max_tokens=32):
        import numpy as np
        self.np = np
        self.model = Student.load(directory, device)
        self.prefix = self.model.prefix
        if self.prefix:
            max_tokens += len(load_tokenizer(directory).encode(self.prefix).ids)
        self.tokenizer = load_tokenizer(directory)
        self.device = device
        self.max_tokens = max_tokens

    @torch.no_grad()
    def embed(self, text):
        ids = self.tokenizer.encode(self.prefix + text).ids
        if len(ids) > self.max_tokens:
            ids = ids[:self.max_tokens - 1] + [ids[-1]]
        x = torch.tensor([ids], device=self.device)
        v = self.model(x, torch.ones_like(x))[0].float().cpu().numpy()
        return v / self.np.float32(self.np.linalg.norm(v))


class FrozenEmbedder:
    """A frozen stock model run through the terrain's own ONNX pipeline (neural/embedder.py, a
    configuration from neural/models.json), then a trained linear map to the teacher's 1,024
    dimensions, unit length. Saved as student.json (kind "frozen") and projection.safetensors."""

    def __init__(self, directory, threads=4):
        import sys
        import numpy as np
        from safetensors.numpy import load_file
        repo = Path(__file__).resolve().parents[2]
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from neural.embedder import Embedder as Terrain
        d = Path(directory)
        self.meta = json.loads((d / "student.json").read_text())
        w = load_file(str(d / "projection.safetensors"))
        self.W, self.b = w["weight"].astype(np.float32), w["bias"].astype(np.float32)
        self.base = Terrain(self.meta["configuration"], threads=threads)
        self.np = np

    def embed(self, text):
        v = self.W @ self.base.embed(text) + self.b
        return v / self.np.float32(self.np.linalg.norm(v))


def load_embedder(directory, device="cpu", threads=4):
    meta = json.loads((Path(directory) / "student.json").read_text())
    if meta.get("kind") == "frozen":
        return FrozenEmbedder(directory, threads=threads)
    return Embedder(directory, device)
