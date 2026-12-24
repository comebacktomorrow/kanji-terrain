"""The distilled student as a Core ML model for the phone (neural/distil/README.md, "Shipping").

Traces a student directory (student.py) at a fixed shape, 34 tokens ([CLS], 32 of the string,
[SEP]) padded with an attention mask, and converts it to an ML Program. Then checks it against
the PyTorch student on strings from the test split, on the CPU in float32 and on the Neural
Engine in float16. Writes, to the output directory (git-ignored: a student trained on
WaniKani-derived strings, as bge-small-v2 is, stays private):

  MeaningStudent.mlpackage   input_ids, attention_mask (int32, 1 x 34) -> embedding (1 x 1024, unit length)
  tokenizer.json             the student's WordPiece tokenizer
  manifest.json              what the phone reads: kind, shape, pad id, dims, the check's numbers

    neural/.venv/bin/python neural/distil/coreml.py dist/distil/runs/bge-small-ship/epoch-10 \
        --out dist/distil/models/bge-small-v2
    neural/.venv/bin/python neural/distil/coreml.py dist/distil/runs/bge-small-jmdict/epoch-10 \
        --out dist/distil/models/bge-small-jmdict --name bge-small-jmdict
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
from student import Student, load_tokenizer  # noqa: E402

TOKENS = 34


class PlainBert(torch.nn.Module):
    """The student written out plainly (a BERT encoder, its [CLS] row, the projection, unit
    length), from its own weights: transformers 5's mask helpers don't convert to Core ML, and
    this graph does. Checked against the student itself before converting."""

    def __init__(self, student):
        super().__init__()
        enc = student.encoder
        cfg = enc.config
        self.heads = cfg.num_attention_heads
        self.d = cfg.hidden_size
        self.hd = cfg.hidden_size // cfg.num_attention_heads
        self.scale = 1.0 / float(self.hd) ** 0.5
        self.eps = cfg.layer_norm_eps
        e = enc.embeddings
        self.word, self.position, self.token_type = (e.word_embeddings, e.position_embeddings,
                                                     e.token_type_embeddings)
        self.emb_norm = e.LayerNorm
        self.layers = enc.encoder.layer
        self.proj = student.proj
        if student.pooling != "cls":
            raise SystemExit("PlainBert takes the [CLS] row; this student pools another way")

    def forward(self, input_ids, attention_mask):
        # Shapes are constants (1 x TOKENS): no sizes read from tensors, which Core ML can't take.
        ids = input_ids.long()
        h = self.word(ids) + self.position.weight[:TOKENS].unsqueeze(0) + self.token_type.weight[0]
        h = self.emb_norm(h)
        bias = (1.0 - attention_mask.float()).reshape(1, 1, 1, TOKENS) * -10000.0
        for layer in self.layers:
            att = layer.attention

            def split(x):
                return x.reshape(1, TOKENS, self.heads, self.hd).permute(0, 2, 1, 3)
            q = split(att.self.query(h))
            k = split(att.self.key(h))
            v = split(att.self.value(h))
            w = torch.softmax(torch.matmul(q, k.permute(0, 1, 3, 2)) * self.scale + bias, dim=-1)
            ctx = torch.matmul(w, v).permute(0, 2, 1, 3).reshape(1, TOKENS, self.d)
            h = att.output.LayerNorm(att.output.dense(ctx) + h)
            mid = torch.nn.functional.gelu(layer.intermediate.dense(h))
            h = layer.output.LayerNorm(layer.output.dense(mid) + h)
        v = self.proj(h[:, 0])
        return v / torch.sqrt(torch.sum(v * v, dim=-1, keepdim=True))


def source_name(path):
    """The student's folder as the manifest names it: relative to this repository. The manifest
    goes to phones, so it must not carry a path on this machine."""
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        raise SystemExit(f"{path} is outside {REPO.name}: the manifest can't name it") from None


def encode(tok, text):
    ids = tok.encode(text).ids
    if len(ids) > TOKENS:
        ids = ids[:TOKENS - 1] + [ids[-1]]
    x = np.zeros((1, TOKENS), dtype=np.int32)
    m = np.zeros((1, TOKENS), dtype=np.int32)
    x[0, :len(ids)] = ids
    m[0, :len(ids)] = 1
    return x, m


def main(argv=None):
    import coremltools as ct
    p = argparse.ArgumentParser()
    p.add_argument("student")
    p.add_argument("--out", required=True)
    p.add_argument("--name", default="bge-small-v2")
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    p.add_argument("--check", type=int, default=300)
    a = p.parse_args(argv)
    out = Path(a.out)
    source = source_name(a.student)
    out.mkdir(parents=True, exist_ok=True)

    student = Student.load(a.student, "cpu").float().eval()
    tok = load_tokenizer(a.student)
    model = PlainBert(student).eval()
    # The plain graph must be the student: a few strings, padded as the phone will pad them.
    for t in ["region", "to be lowered", "area of land", "a very long phrase " * 6]:
        x, m = encode(tok, t)
        with torch.no_grad():
            got = model(torch.from_numpy(x), torch.from_numpy(m))[0]
            ref = student(torch.from_numpy(x).long()[:, :int(m.sum())],
                          torch.from_numpy(m).long()[:, :int(m.sum())])[0]
        assert float(got @ ref) > 0.99999, (t, float(got @ ref))
    x0, m0 = encode(tok, "region")
    with torch.no_grad():
        traced = torch.jit.trace(model, (torch.from_numpy(x0), torch.from_numpy(m0)))
    mlmodel = ct.convert(
        traced,
        inputs=[ct.TensorType(name="input_ids", shape=(1, TOKENS), dtype=np.int32),
                ct.TensorType(name="attention_mask", shape=(1, TOKENS), dtype=np.int32)],
        outputs=[ct.TensorType(name="embedding")],
        convert_to="mlprogram",
        compute_precision=ct.precision.FLOAT16,
        minimum_deployment_target=ct.target.iOS16,
    )
    mlmodel.short_description = (f"{a.name}: a typed meaning as a unit vector in the terrain's "
                                 "Qwen3-Embedding space (practice-sink labels).")
    package = out / "MeaningStudent.mlpackage"
    if package.exists():
        shutil.rmtree(package)
    mlmodel.save(str(package))
    shutil.copy(Path(a.student) / "tokenizer.json", out / "tokenizer.json")

    # The check: the PyTorch student against Core ML, CPU float32-ish and the Neural Engine.
    rows = [json.loads(line) for line in (Path(a.data) / "strings.jsonl").read_text().splitlines()]
    rng = np.random.default_rng(20261124)
    texts = [rows[i]["text"] for i in rng.choice(
        [i for i, r in enumerate(rows) if r["split"] == "test"], a.check, replace=False)]
    results = {}
    for unit, cu in (("cpu", ct.ComputeUnit.CPU_ONLY), ("ane", ct.ComputeUnit.CPU_AND_NE)):
        m = ct.models.MLModel(str(package), compute_units=cu)
        cos = []
        for t in texts:
            x, mask = encode(tok, t)
            with torch.no_grad():
                ref = model(torch.from_numpy(x), torch.from_numpy(mask))[0].numpy()
            got = np.asarray(m.predict({"input_ids": x, "attention_mask": mask})["embedding"],
                             dtype=np.float32).reshape(-1)
            got = got / np.linalg.norm(got)
            cos.append(float(ref @ got))
        cos = np.array(cos)
        results[unit] = {"min": float(cos.min()), "median": float(np.median(cos))}
        print(unit, results[unit], flush=True)

    manifest = {
        "kind": "student", "name": a.name, "format": "meaning_model_v1",
        "source": source,
        "model": "MeaningStudent.mlpackage", "tokenizer": "tokenizer.json",
        "tokenizer_kind": "wordpiece", "tokens": TOKENS, "pad_id": 0, "dims": 1024,
        "prefix": "", "inputs": ["input_ids", "attention_mask"], "output": "embedding",
        "unit_length": True, "space": "qwen3-embedding-0.6b-instruct",
        "label_version": "meaning_labels_v5",
        "check": {"strings": len(texts), "against": "PyTorch student, float32", **results},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    size = sum(f.stat().st_size for f in package.rglob("*") if f.is_file())
    print(f"saved {package} ({size / 2**20:.1f} MB)")


if __name__ == "__main__":
    main()
