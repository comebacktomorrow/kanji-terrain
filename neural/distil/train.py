"""Train a small student to reproduce the teacher's meaning vectors (neural/distil/README.md,
part 2).

Student: a small English encoder (bge-small-en-v1.5 by default) with its own pooling, then a
linear projection to the teacher's 1,024 dimensions, scaled to unit length. No instruction
prefix: the teacher's vectors already carry it. At most 32 tokens.

Loss: (1 - cosine to the teacher) + `--rel` x the mean squared difference between the student's
and the teacher's in-batch pairwise cosines (the relational term). AdamW, a lower learning rate
for the encoder than for the projection, linear warmup then linear decay. Train split only; the
test split is scored after every epoch.

Resumable: a full checkpoint (model, optimiser, schedule, position) is written every
`--save-every` steps and at the end of every epoch, and each epoch's weights are kept. Rerunning
the same command continues from the last checkpoint. A guard saves and stops if the Mac's memory
pressure turns critical or free disk falls below 10 GB.

    neural/.venv/bin/python neural/distil/train.py --base dist/distil/base/bge-small-en-v1.5 \
        --run dist/distil/runs/bge-small
    neural/.venv/bin/python neural/distil/train.py --recipe bge-small-jmdict   # as shipped
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from student import Student, load_tokenizer  # noqa: E402

MIN_FREE_GB = 10
RECIPES = json.loads((Path(__file__).resolve().parent / "recipes.json").read_text())


def log(msg, path):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(path, "a") as f:
        f.write(line + "\n")


def pressure_critical():
    """macOS memory pressure level: 1 normal, 2 warning, 4 critical."""
    try:
        level = int(subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                                   capture_output=True, text=True).stdout.strip())
    except ValueError:
        return False
    return level >= 4


def free_gb(path):
    return shutil.disk_usage(path).free / 2**30


def load_data(data, tokenizer, max_tokens, prefix=""):
    rows = [json.loads(line) for line in (data / "strings.jsonl").read_text().splitlines()]
    vectors = np.load(data / "vectors.f16.npy", mmap_mode="r")
    manifest = json.loads((data / "manifest.json").read_text())
    assert manifest["rows"] == len(rows) == len(vectors)
    if prefix:  # `max_tokens` counts the string's own tokens; the prompt comes on top
        max_tokens += len(tokenizer.encode(prefix).ids)
    texts = [prefix + r["text"] for r in rows]
    enc = tokenizer.encode_batch(texts)
    ids = np.zeros((len(texts), max_tokens), dtype=np.int32)
    lengths = np.empty(len(texts), dtype=np.int16)
    truncated = 0
    for i, e in enumerate(enc):
        x = e.ids
        if len(x) > max_tokens:
            x = x[:max_tokens - 1] + [x[-1]]  # keep the closing [SEP]
            truncated += 1
        ids[i, :len(x)] = x
        lengths[i] = len(x)
    split = np.array([r["split"] for r in rows])
    return rows, np.asarray(vectors), ids, lengths, split, truncated, manifest


def batch_tensors(ids, lengths, idx, device):
    n = int(lengths[idx].max())
    x = torch.from_numpy(ids[idx, :n].astype(np.int64))
    mask = (torch.arange(n)[None, :] < torch.from_numpy(lengths[idx].astype(np.int64))[:, None])
    return x.to(device), mask.long().to(device)


def loss_fn(s, t, rel):
    cos = (s * t).sum(-1)
    point = (1 - cos).mean()
    if rel:
        ss, tt = s @ s.T, t @ t.T
        off = ~torch.eye(len(s), dtype=torch.bool, device=s.device)
        relational = ((ss - tt)[off] ** 2).mean()
    else:
        relational = torch.zeros((), device=s.device)
    return point + rel * relational, point.detach(), relational.detach()


@torch.no_grad()
def score(model, ids, lengths, vectors, idx, device, batch=256):
    model.eval()
    out = []
    for k in range(0, len(idx), batch):
        b = idx[k:k + batch]
        x, m = batch_tensors(ids, lengths, b, device)
        s = model(x, m).float().cpu().numpy()
        t = vectors[b].astype(np.float32)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        out.append((s * t).sum(1))
    model.train()
    if device.type == "mps":  # give back the scoring batches' memory before training resumes
        torch.mps.empty_cache()
    c = np.concatenate(out)
    return {"n": int(len(c)), "mean": float(c.mean()), "p1": float(np.percentile(c, 1)),
            "p5": float(np.percentile(c, 5)), "min": float(c.min())}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--recipe", choices=sorted(RECIPES), default=None,
                   help="a shipped model's settings (recipes.json); anything given as well wins")
    p.add_argument("--base", help="the student's base model directory")
    p.add_argument("--run", help="output directory (git-ignored)")
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    p.add_argument("--epochs", type=int, default=4)
    p.add_argument("--batch", type=int, default=256)
    p.add_argument("--lr-encoder", type=float, default=3e-5)
    p.add_argument("--lr-head", type=float, default=1e-3)
    p.add_argument("--weight-decay", type=float, default=0.01)
    p.add_argument("--warmup", type=float, default=0.05, help="share of all steps")
    p.add_argument("--rel", type=float, default=1.0, help="weight of the relational term")
    p.add_argument("--max-tokens", type=int, default=32)
    p.add_argument("--pooling", default=None, help="cls or mean (default: the base model's own)")
    p.add_argument("--prefix", default="", help="put before every string (a task prompt)")
    p.add_argument("--freeze-token-table", action="store_true",
                   help="keep the token embedding table fixed (EmbeddingGemma: half its weights)")
    p.add_argument("--keep-epochs", type=int, default=None,
                   help="keep only the last N epochs' weights (large students)")
    p.add_argument("--dropout", type=float, default=None,
                   help="the encoder's dropout (default: the base model's own, 0.1 for BGE)")
    p.add_argument("--save-every", type=int, default=500)
    p.add_argument("--seed", type=int, default=20261122)
    p.add_argument("--ship", action="store_true",
                   help="the model to ship: train on the test split and the held-out terrain "
                        "meanings too (the label check's typed answers stay out)")
    p.add_argument("--exclude-source", action="append", default=None,
                   help="leave a source's strings out of training (e.g. typo); repeatable")
    p.add_argument("--only-listed-in", default=None,
                   help="train only on strings this source has in its own right (e.g. jmdict), "
                        "whichever source names them: a string only WaniKani, the terrain or a "
                        "typed answer supplies is left out")
    p.add_argument("--train-limit", type=int, default=None,
                   help="train on a seeded subset this size (a recipe check: can it overfit?)")
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    named = p.parse_known_args(argv)[0].recipe
    if named:
        p.set_defaults(**RECIPES[named]["train"])
    a = p.parse_args(argv)
    del a.recipe  # the settings themselves are what the run records
    if not a.base or not a.run:
        p.error("--base and --run are needed (or --recipe)")

    run, data = Path(a.run), Path(a.data)
    if subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", str(run / "x")]).returncode:
        raise SystemExit(f"{run} is not git-ignored")
    run.mkdir(parents=True, exist_ok=True)
    logf = run / "train.log"
    cfg_path = run / "config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text())
        changed = {k: (cfg[k], v) for k, v in vars(a).items()
                   if k not in ("device", "save_every") and cfg.get(k) != v}
        if changed:
            raise SystemExit(f"{run} was started with other settings: {changed}")
    else:
        cfg = vars(a)
        cfg_path.write_text(json.dumps(cfg, indent=1))

    torch.manual_seed(a.seed)
    device = torch.device(a.device)
    tokenizer = load_tokenizer(a.base)
    rows, vectors, ids, lengths, split, truncated, manifest = load_data(data, tokenizer,
                                                                       a.max_tokens, a.prefix)
    train_idx = np.flatnonzero(split == "train")
    if a.ship:
        source = np.array([r["source"] for r in rows])
        train_idx = np.flatnonzero((split == "train") | (split == "test")
                                   | ((split == "holdout") & (source == "terrain")))
    if a.exclude_source:
        source = np.array([r["source"] for r in rows])
        train_idx = train_idx[~np.isin(source[train_idx], a.exclude_source)]
    if a.only_listed_in:
        listed = np.array([a.only_listed_in in r["sources"] for r in rows])
        train_idx = train_idx[listed[train_idx]]
        assert all(rows[i]["split"] != "holdout" for i in train_idx)
    if a.train_limit:
        train_idx = np.sort(np.random.default_rng(a.seed).choice(train_idx, a.train_limit,
                                                                 replace=False))
    test_idx = np.flatnonzero(split == "test")
    log(f"data: {len(rows)} strings, train {len(train_idx)}, test {len(test_idx)}, "
        f"truncated to {a.max_tokens} tokens: {truncated}; teacher {manifest['recipe_sha256'][:12]}",
        logf)

    model = Student(a.base, pooling=a.pooling, dropout=a.dropout, prefix=a.prefix,
                    freeze_token_table=a.freeze_token_table).to(device)
    head = [p_ for n, p_ in model.named_parameters() if n.startswith("proj.")]
    enc = [p_ for n, p_ in model.named_parameters()
           if not n.startswith("proj.") and p_.requires_grad]
    opt = torch.optim.AdamW([{"params": enc, "lr": a.lr_encoder},
                             {"params": head, "lr": a.lr_head}], weight_decay=a.weight_decay)
    steps_per_epoch = len(train_idx) // a.batch
    total = steps_per_epoch * a.epochs
    warm = max(1, int(total * a.warmup))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: (s + 1) / warm if s < warm else max(0.0, (total - s) / (total - warm)))

    state = {"epoch": 0, "step_in_epoch": 0, "step": 0, "history": []}
    ckpt = run / "last.pt"
    if ckpt.exists():
        c = torch.load(ckpt, map_location="cpu", weights_only=False)
        model.load_state_dict(c["model"])
        opt.load_state_dict(c["opt"])
        sched.load_state_dict(c["sched"])
        state = c["state"]
        log(f"resumed at epoch {state['epoch'] + 1}, step {state['step_in_epoch']} of "
            f"{steps_per_epoch}", logf)
    log(f"student {model.describe()}, {sum(p_.numel() for p_ in model.parameters()) / 1e6:.1f}M "
        f"parameters, device {device}, {total} steps", logf)

    def save(tag=None):
        payload = {"model": model.state_dict(), "opt": opt.state_dict(),
                   "sched": sched.state_dict(), "state": state, "config": cfg}
        tmp = run / "last.tmp.pt"
        torch.save(payload, tmp)
        os.replace(tmp, ckpt)
        if tag:
            model.save(run / tag)

    model.train()
    t_start = time.perf_counter()
    steps_this_run = 0
    while state["epoch"] < a.epochs:
        order = np.random.default_rng(a.seed + state["epoch"]).permutation(train_idx)
        acc = {"loss": 0.0, "point": 0.0, "rel": 0.0, "n": 0}
        for k in range(state["step_in_epoch"], steps_per_epoch):
            b = order[k * a.batch:(k + 1) * a.batch]
            x, m = batch_tensors(ids, lengths, b, device)
            t = torch.from_numpy(vectors[b].astype(np.float32)).to(device)
            t = F.normalize(t, dim=-1)
            s = model(x, m)
            loss, point, relational = loss_fn(s, t, a.rel)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            state["step_in_epoch"] = k + 1
            state["step"] += 1
            steps_this_run += 1
            acc["loss"] += float(loss); acc["point"] += float(point)
            acc["rel"] += float(relational); acc["n"] += 1
            if state["step"] % 100 == 0:
                el = time.perf_counter() - t_start
                rate = steps_this_run / el
                left = total - state["step"]
                log(f"epoch {state['epoch'] + 1} step {k + 1}/{steps_per_epoch}: loss "
                    f"{acc['loss'] / acc['n']:.5f} (1-cos {acc['point'] / acc['n']:.5f}, rel "
                    f"{acc['rel'] / acc['n']:.6f}), {rate:.2f} steps/s, eta "
                    f"{left / rate / 60:.0f} min", logf)
                acc = {"loss": 0.0, "point": 0.0, "rel": 0.0, "n": 0}
            if state["step"] % a.save_every == 0:
                save()
                if pressure_critical() or free_gb(run) < MIN_FREE_GB:
                    log(f"GUARD: memory pressure critical or under {MIN_FREE_GB} GB free "
                        f"({free_gb(run):.1f} GB); saved, stopping. Rerun to resume.", logf)
                    return 2
        val = score(model, ids, lengths, vectors, test_idx, device)
        fit = score(model, ids, lengths, vectors, train_idx[:10000], device)
        state["history"].append({"epoch": state["epoch"] + 1, "test": val, "train": fit,
                                 "seconds": round(time.perf_counter() - t_start, 1)})
        log(f"epoch {state['epoch'] + 1} done: test cosine mean {val['mean']:.5f}, "
            f"p1 {val['p1']:.5f}, min {val['min']:.5f}; train (up to 10k) mean "
            f"{fit['mean']:.5f}", logf)
        state["epoch"] += 1
        state["step_in_epoch"] = 0
        save(tag=f"epoch-{state['epoch']}")
        if a.keep_epochs:
            for old in range(1, state["epoch"] - a.keep_epochs + 1):
                shutil.rmtree(run / f"epoch-{old}", ignore_errors=True)
    (run / "history.json").write_text(json.dumps(state["history"], indent=1))
    log("training done", logf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
