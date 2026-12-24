"""Frozen baseline: a stock model left as it is, and only a linear map from its vectors to the
teacher's 1,024 dimensions trained (cosine loss), on the precomputed features of
frozen_embed.py. Shows how close the stock model starts. Saves a student directory that
eval.py and corrector.py load (kind "frozen").

    neural/.venv/bin/python neural/distil/frozen.py embeddinggemma-2-similarity \
        --run dist/distil/runs/gemma-frozen
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("configuration")
    p.add_argument("--run", required=True)
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--batch", type=int, default=1024)
    p.add_argument("--lr", type=float, default=2e-3)
    p.add_argument("--seed", type=int, default=20261122)
    a = p.parse_args(argv)
    data, run = Path(a.data), Path(a.run)
    run.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(a.seed)

    rows = [json.loads(line) for line in (data / "strings.jsonl").read_text().splitlines()]
    fdir = data / "frozen" / a.configuration
    feats = np.load(fdir / "features.f16.npy").astype(np.float32)
    index = np.load(fdir / "index.npy")
    teacher = np.load(data / "vectors.f16.npy", mmap_mode="r")[index].astype(np.float32)
    teacher /= np.linalg.norm(teacher, axis=1, keepdims=True)
    split = np.array([rows[i]["split"] for i in index])
    tr, te = np.flatnonzero(split == "train"), np.flatnonzero(split == "test")
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    X, T = torch.from_numpy(feats).to(dev), torch.from_numpy(teacher).to(dev)
    lin = torch.nn.Linear(X.shape[1], T.shape[1]).to(dev)
    opt = torch.optim.Adam(lin.parameters(), lr=a.lr)
    steps = a.epochs * (len(tr) // a.batch)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    rng = np.random.default_rng(a.seed)
    log = run / "train.log"

    def score(idx):
        with torch.no_grad():
            c = (F.normalize(lin(X[idx]), dim=-1) * T[idx]).sum(-1).cpu().numpy()
        return float(c.mean()), float(np.percentile(c, 1))

    for ep in range(a.epochs):
        order = rng.permutation(tr)
        for k in range(len(tr) // a.batch):
            b = torch.from_numpy(order[k * a.batch:(k + 1) * a.batch]).to(dev)
            loss = (1 - (F.normalize(lin(X[b]), dim=-1) * T[b]).sum(-1)).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
        m, p1 = score(torch.from_numpy(te).to(dev))
        line = (f"{time.strftime('%H:%M:%S')} epoch {ep + 1}: train loss {float(loss):.5f}, "
                f"test cosine mean {m:.5f} p1 {p1:.5f}")
        print(line, flush=True)
        with open(log, "a") as f:
            f.write(line + "\n")

    from safetensors.numpy import save_file
    save_file({"weight": lin.weight.detach().cpu().numpy(), "bias": lin.bias.detach().cpu().numpy()},
              str(run / "projection.safetensors"))
    spec = json.loads((REPO / "neural/models.json").read_text())
    model = spec["models"][spec["configurations"][a.configuration]["model"]]
    base = REPO / "sources/models" / spec["configurations"][a.configuration]["model"]
    size = sum((base / f).stat().st_size for f in model["files"])
    (run / "student.json").write_text(json.dumps(
        {"kind": "frozen", "configuration": a.configuration, "dims": 1024,
         "base_float32_bytes": size, "base_parameters": model.get("parameters")}, indent=1))


if __name__ == "__main__":
    main()
