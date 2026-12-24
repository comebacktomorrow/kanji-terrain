"""Frozen-student features: embed the distillation strings with a stock model through the
terrain's own ONNX pipeline (neural/embedder.py, a configuration from neural/models.json), for
the frozen baseline (frozen.py). Strings are taken in strings.jsonl order, skipping sources
given with --skip-train-source in the train split (the generated misspellings, by default).

Several processes can share the work (--part k --parts n); each writes resumable chunks to
dist/distil/frozen/<configuration>/part-k/chunk-NNNNN.npy (float16), and `join` assembles
features.f16.npy plus index.npy (the strings.jsonl rows embedded).

    neural/.venv/bin/python neural/distil/frozen_embed.py embed embeddinggemma-2-similarity --part 0 --parts 3
    neural/.venv/bin/python neural/distil/frozen_embed.py join embeddinggemma-2-similarity --parts 3
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
CHUNK = 2048


def selected(data, skip):
    rows = [json.loads(line) for line in (data / "strings.jsonl").read_text().splitlines()]
    idx = [i for i, r in enumerate(rows) if not (r["split"] == "train" and r["source"] in skip)]
    return rows, np.array(idx)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["embed", "join"])
    p.add_argument("configuration")
    p.add_argument("--part", type=int, default=0)
    p.add_argument("--parts", type=int, default=1)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--skip-train-source", action="append", default=None)
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    a = p.parse_args(argv)
    data = Path(a.data)
    skip = a.skip_train_source if a.skip_train_source is not None else ["typo"]
    out = data / "frozen" / a.configuration
    rows, idx = selected(data, skip)

    if a.command == "join":
        parts = []
        for k in range(a.parts):
            mine = idx[k::a.parts]
            n_chunks = (len(mine) + CHUNK - 1) // CHUNK
            chunks = [out / f"part-{k}" / f"chunk-{c:05d}.npy" for c in range(n_chunks)]
            missing = [c for c in chunks if not c.exists()]
            if missing:
                raise SystemExit(f"part {k}: {len(missing)} chunks missing")
            parts.append((mine, np.concatenate([np.load(c) for c in chunks])))
        order = np.concatenate([m for m, _ in parts])
        feats = np.concatenate([f for _, f in parts])
        sort = np.argsort(order)
        np.save(out / "features.f16.npy", feats[sort])
        np.save(out / "index.npy", order[sort])
        (out / "features.json").write_text(json.dumps(
            {"configuration": a.configuration, "rows": int(len(order)), "skip_train_source": skip,
             "dims": int(feats.shape[1])}, indent=1))
        print(f"joined {len(order)} x {feats.shape[1]}")
        return

    from neural.embedder import Embedder
    emb = Embedder(a.configuration, threads=a.threads)
    mine = idx[a.part::a.parts]
    d = out / f"part-{a.part}"
    d.mkdir(parents=True, exist_ok=True)
    (out / "recipe.json").write_text(json.dumps(emb.recipe, indent=1, ensure_ascii=False))
    n_chunks = (len(mine) + CHUNK - 1) // CHUNK
    t0 = time.perf_counter()
    done = 0
    for c in range(n_chunks):
        path = d / f"chunk-{c:05d}.npy"
        if path.exists():
            continue
        part = mine[c * CHUNK:(c + 1) * CHUNK]
        vecs = np.stack([emb.embed(rows[i]["text"]) for i in part]).astype(np.float16)
        np.save(d / f"chunk-{c:05d}.tmp.npy", vecs)
        os.replace(d / f"chunk-{c:05d}.tmp.npy", path)
        done += len(part)
        rate = done / (time.perf_counter() - t0)
        left = sum(1 for k in range(c + 1, n_chunks)
                   if not (d / f"chunk-{k:05d}.npy").exists()) * CHUNK
        print(f"{time.strftime('%H:%M:%S')} part {a.part}: chunk {c + 1}/{n_chunks}, "
              f"{rate:.0f} strings/s, eta {left / rate / 60:.0f} min", flush=True)


if __name__ == "__main__":
    main()
