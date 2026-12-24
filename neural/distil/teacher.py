"""Teacher vectors for the distillation string set (neural/distil/README.md, step 3).

The teacher is stock Qwen3-Embedding-0.6B with the terrain's configuration
(`qwen3-embedding-0.6b-instruct`: its prefix, last-token pooling, unit length, 1,024 dims). It
runs as the Core ML port (NomaDamas/qwen3-embedding-0.6b-ane, "port B") on the Mac's GPU, one
string per call: on 2026-11-22 that port reproduced all 22,778 stored terrain vectors at a
minimum cosine of 0.99993 (~/tmp/qwen3-port-test/REPORT.md), and it is about five times faster
than the terrain's ONNX pipeline on the CPU.

Subcommands, each run from the kanji-terrain root:

  reference   with neural/.venv (ONNX Runtime): the terrain's own pipeline on a seeded sample
              of 300 strings of strings.jsonl -> check-reference.npz
  check       with a Python that has coremltools: port B on the GPU on the same 300; refuses
              (exit 1) if any cosine is below 0.9999 -> check.json
  run         port B over every string, in shards, resumable; refuses unless check passed
  finish      join the shards into vectors.f16.npy, write manifest.json and manifest.jsonl,
              and compare every terrain string's vector with the terrain file's stored one

Outputs go to --out (default dist/distil), which must be git-ignored.
"""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
CONFIG = "qwen3-embedding-0.6b-instruct"
PREFIX = ("Instruct: Given an English word or short phrase, retrieve English words and phrases "
          "that mean the same or nearly the same\nQuery:")
PORT_B = Path.home() / "tmp/qwen3-port-test/downloads/B"
SAMPLE = 300
SAMPLE_SEED = 20261122
MIN_COSINE = 0.9999   # the recipe's rule for another runtime (practice-sink labels.py)
SHARD = 8192
BUCKETS = [64, 128, 256, 512]
NEG = -10000.0
PORT_B_FILES = ["Qwen3EmbeddingText.mlpackage/Data/com.apple.CoreML/model.mlmodel",
                "Qwen3EmbeddingText.mlpackage/Data/com.apple.CoreML/weights/weight.bin",
                "embeddings.bf16", "tokenizer.json", "manifest.json"]


def log(msg, path=None):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}"
    print(line, flush=True)
    if path:
        with open(path, "a") as f:
            f.write(line + "\n")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def require_ignored(out):
    probe = Path(out) / "vectors.f16.npy"
    if subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", str(probe)]).returncode:
        raise SystemExit(f"{out} is not git-ignored: refusing to write WaniKani-derived data there")


def read_strings(out):
    path = Path(out) / "strings.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return rows, sha256_file(path)


def sample_indices(n):
    rng = np.random.default_rng(SAMPLE_SEED)
    return sorted(int(i) for i in rng.choice(n, SAMPLE, replace=False))


class PortB:
    """Port B as its card says: host-side tokens and bf16 token rows, one embed_S call with the
    causal bias and the one-hot pool row. One string per call."""

    def __init__(self, root=PORT_B, units="gpu"):
        import coremltools as ct
        import tokenizers
        self.ct = ct
        self.root = Path(root)
        self.units = {"gpu": ct.ComputeUnit.CPU_AND_GPU, "ane": ct.ComputeUnit.CPU_AND_NE,
                      "cpu": ct.ComputeUnit.CPU_ONLY}[units]
        self.tokenizer = tokenizers.Tokenizer.from_file(str(self.root / "tokenizer.json"))
        self.tokenizer.no_padding()
        manifest = json.loads((self.root / "manifest.json").read_text())
        rows, self.dim = manifest["token_table"]["shape"]
        self.table = np.memmap(self.root / "embeddings.bf16", dtype="<u2", mode="r",
                               shape=(rows, self.dim))
        self.models = {}

    def model(self, s):
        if s not in self.models:
            self.models[s] = self.ct.models.MLModel(
                str(self.root / "Qwen3EmbeddingText.mlpackage"), compute_units=self.units,
                function_name=f"embed_{s}")
        return self.models[s]

    def ids(self, text):
        ids = self.tokenizer.encode(PREFIX + text, add_special_tokens=True).ids
        if len(ids) > BUCKETS[-1]:
            ids = ids[:BUCKETS[-1] - 1] + [ids[-1]]
        return ids

    def embed(self, text):
        ids = self.ids(text)
        n = len(ids)
        s = next(b for b in BUCKETS if b >= n)
        k = max(8, s // 32)
        x = np.zeros((1, s, self.dim), dtype=np.float16)
        bits = np.asarray(self.table[np.asarray(ids)], dtype=np.uint32) << 16
        x[0, :n] = bits.view(np.float32).astype(np.float16)
        bias = np.full((1, 1, s, s), NEG, dtype=np.float16)
        bias[0, 0, :n, :n][np.tril(np.ones((n, n), dtype=bool))] = 0
        idx = np.arange(n, s)
        bias[0, 0, idx, idx] = 0
        pool = np.zeros((k, s), dtype=np.float16)
        pool[0, n - 1] = 1
        out = self.model(s).predict({"inputs_embeds": x, "causal_bias": bias, "pool": pool})
        v = np.asarray(out["embedding"], dtype=np.float32)[0]
        return v / np.float32(np.linalg.norm(v)), n


def cmd_reference(a):
    sys.path.insert(0, str(REPO))
    from neural.embedder import Embedder
    rows, digest = read_strings(a.out)
    idx = sample_indices(len(rows))
    emb = Embedder(CONFIG)
    t0 = time.perf_counter()
    vecs = np.stack([emb.embed(rows[i]["text"]) for i in idx])
    dt = time.perf_counter() - t0
    np.savez(Path(a.out) / "check-reference.npz", indices=np.array(idx), vectors=vecs,
             strings_sha256=digest, recipe=json.dumps(emb.recipe))
    log(f"reference: {len(idx)} strings with the terrain pipeline in {dt:.1f} s")


def cmd_check(a):
    rows, digest = read_strings(a.out)
    ref = np.load(Path(a.out) / "check-reference.npz")
    if str(ref["strings_sha256"]) != digest:
        raise SystemExit("check-reference.npz was made from another strings.jsonl: rerun reference")
    idx = [int(i) for i in ref["indices"]]
    b = PortB(a.port_b, a.units)
    t0 = time.perf_counter()
    b.embed("warm up")
    load = time.perf_counter() - t0
    t0 = time.perf_counter()
    got = np.stack([b.embed(rows[i]["text"])[0] for i in idx])
    per = (time.perf_counter() - t0) / len(idx)
    cos = (got.astype(np.float64) * ref["vectors"]).sum(1)
    # What float16 storage costs, on the same strings.
    f16 = got.astype(np.float16).astype(np.float64)
    f16 /= np.linalg.norm(f16, axis=1, keepdims=True)
    cos16 = (f16 * ref["vectors"]).sum(1)
    order = np.argsort(cos)
    result = {
        "passed": bool(cos.min() >= MIN_COSINE), "rule": MIN_COSINE, "units": a.units,
        "count": len(idx), "min": float(cos.min()), "p1": float(np.percentile(cos, 1)),
        "median": float(np.median(cos)), "below_rule": int((cos < MIN_COSINE).sum()),
        "float16_stored": {"min": float(cos16.min()), "median": float(np.median(cos16))},
        "by_source": {s: {"n": int(sum(rows[i]["source"] == s for i in idx)),
                          "min": float(min(c for i, c in zip(idx, cos) if rows[i]["source"] == s))}
                      for s in sorted({rows[i]["source"] for i in idx})},
        "worst": [[rows[idx[j]]["text"], float(cos[j])] for j in order[:10]],
        "load_seconds": load, "seconds_per_string": per, "strings_sha256": digest,
    }
    (Path(a.out) / "check.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    if not result["passed"]:
        raise SystemExit(f"check failed: minimum cosine {cos.min():.6f} < {MIN_COSINE}")


def cmd_run(a):
    out = Path(a.out)
    require_ignored(out)
    rows, digest = read_strings(out)
    check = json.loads((out / "check.json").read_text())
    if not check["passed"] or check["strings_sha256"] != digest or check["units"] != a.units:
        raise SystemExit("no passing check.json for this strings.jsonl and compute unit")
    shards = out / "teacher"
    shards.mkdir(exist_ok=True)
    state_path = shards / "state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state["strings_sha256"] != digest:
            raise SystemExit("teacher/ holds shards of another strings.jsonl: move it aside")
    else:
        state = {"strings_sha256": digest, "shard": SHARD, "units": a.units, "runs": []}
        state_path.write_text(json.dumps(state, indent=1))
    logf = out / "teacher.log"
    n_shards = (len(rows) + SHARD - 1) // SHARD
    todo = [k for k in range(n_shards) if not (shards / f"shard-{k:05d}.npy").exists()]
    log(f"run: {len(rows)} strings, {n_shards} shards, {n_shards - len(todo)} already done, "
        f"units {a.units}", logf)
    if not todo:
        return
    b = PortB(a.port_b, a.units)
    t0 = time.perf_counter()
    b.embed("warm up")
    log(f"model loaded and warmed in {time.perf_counter() - t0:.1f} s", logf)
    run = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "shards": 0, "strings": 0}
    start = time.perf_counter()
    done_strings = 0
    left = sum(min(SHARD, len(rows) - k * SHARD) for k in todo)
    for k in todo:
        lo, hi = k * SHARD, min(len(rows), (k + 1) * SHARD)
        vecs = np.empty((hi - lo, 1024), dtype=np.float16)
        tokens = np.empty(hi - lo, dtype=np.int16)
        for j in range(lo, hi):
            v, n = b.embed(rows[j]["text"])
            vecs[j - lo] = v.astype(np.float16)
            tokens[j - lo] = n
        tmp = shards / f"shard-{k:05d}.tmp.npy"
        np.save(tmp, vecs)
        np.save(shards / f"tokens-{k:05d}.npy", tokens)
        os.replace(tmp, shards / f"shard-{k:05d}.npy")
        done_strings += hi - lo
        el = time.perf_counter() - start
        rate = done_strings / el
        log(f"shard {k + 1}/{n_shards} done: {done_strings}/{left} this run, "
            f"{1000 / rate:.1f} ms/string, eta {(left - done_strings) / rate / 60:.0f} min", logf)
        run["shards"] += 1
        run["strings"] = done_strings
        run["seconds"] = round(el, 1)
        state["runs"] = [r for r in state["runs"] if r.get("started") != run["started"]] + [run]
        state_path.write_text(json.dumps(state, indent=1))
    log("run: all shards done; next: finish", logf)


def cmd_finish(a):
    import sqlite3
    out = Path(a.out)
    require_ignored(out)
    rows, digest = read_strings(out)
    shards = out / "teacher"
    state = json.loads((shards / "state.json").read_text())
    assert state["strings_sha256"] == digest
    n_shards = (len(rows) + SHARD - 1) // SHARD
    missing = [k for k in range(n_shards) if not (shards / f"shard-{k:05d}.npy").exists()]
    if missing:
        raise SystemExit(f"{len(missing)} shards missing: run `run` again")
    vec = np.lib.format.open_memmap(out / "vectors.f16.tmp.npy", mode="w+", dtype=np.float16,
                                    shape=(len(rows), 1024))
    tokens = np.empty(len(rows), dtype=np.int16)
    for k in range(n_shards):
        lo = k * SHARD
        part = np.load(shards / f"shard-{k:05d}.npy")
        vec[lo:lo + len(part)] = part
        tokens[lo:lo + len(part)] = np.load(shards / f"tokens-{k:05d}.npy")
    vec.flush()
    del vec
    os.replace(out / "vectors.f16.tmp.npy", out / "vectors.f16.npy")
    vec = np.load(out / "vectors.f16.npy", mmap_mode="r")
    norms = np.linalg.norm(vec.astype(np.float32), axis=1)

    # Every terrain string against the terrain file's stored float32 vector (a --jmdict-only
    # string set names no terrain file: `check` alone vouches for the port then).
    params = json.loads((out / "build.json").read_text())["params"]
    terrain_vectors = None
    if params["terrain"]:
        db = sqlite3.connect(f"file:{REPO / 'dist' / params['terrain']}?mode=ro", uri=True)
        stored = {t: np.frombuffer(v, dtype="<f4") for t, v in db.execute(
            "SELECT text, vector FROM meaning_vector WHERE model = ?", (CONFIG,))}
        ti = [i for i, r in enumerate(rows) if r["text"] in stored]
        tv = vec[ti].astype(np.float64)
        tv /= np.linalg.norm(tv, axis=1, keepdims=True)
        tcos = (tv * np.stack([stored[rows[i]["text"]] for i in ti])).sum(1)
        terrain_vectors = {
            "count": len(ti), "min": float(tcos.min()), "p1": float(np.percentile(tcos, 1)),
            "median": float(np.median(tcos)), "below_0.9999": int((tcos < 0.9999).sum()),
            "worst": [[rows[ti[j]]["text"], float(tcos[j])] for j in np.argsort(tcos)[:10]]}

    hashes = {f: sha256_file(Path(a.port_b) / f) for f in PORT_B_FILES}
    sys.path.insert(0, str(REPO))
    terrain_model = json.loads((REPO / "neural/models.json").read_text())["models"][
        "qwen3-embedding-0.6b"]
    port_manifest = json.loads((Path(a.port_b) / "manifest.json").read_text())
    recipe = {
        "teacher": f"{CONFIG} (kanji-terrain neural/models.json)",
        "prefix": PREFIX, "prefix_sha256": hashlib.sha256(PREFIX.encode()).hexdigest(),
        "pooling": "last_token", "unit_length": True, "dimensions": 1024, "batch": 1,
        "runtime": {"port": "NomaDamas/qwen3-embedding-0.6b-ane (Core ML), port B",
                    "source_model": port_manifest.get("source_model"),
                    "files_sha256": hashes, "compute_units": state["units"],
                    "macos": platform.mac_ver()[0], "machine": platform.machine()},
        "terrain_model": {"repo": terrain_model["repo"], "revision": terrain_model["revision"],
                          "files_sha256": terrain_model["files"]},
    }
    recipe_hash = hashlib.sha256(json.dumps(
        {k: recipe[k] for k in ("prefix", "pooling", "dimensions")} |
        {"files": hashes}, sort_keys=True).encode()).hexdigest()
    seconds = sum(r.get("seconds", 0) for r in state["runs"])
    manifest = {
        "about": "Teacher vectors for distilling the terrain's meaning embedder. Row i of "
                 "vectors.f16.npy is the vector of line i of manifest.jsonl (and of "
                 "strings.jsonl). " + ("Derived from WaniKani and from Dave's answers: private."
                                       if params["terrain"] else "JMdict's glosses only."),
        "rows": len(rows), "dtype": "float16", "shape": [len(rows), 1024],
        "stored_as": "float32 unit vector from the port, cast to float16 (re-normalise on read)",
        "strings_sha256": digest, "vectors_sha256": sha256_file(out / "vectors.f16.npy"),
        "recipe": recipe, "recipe_sha256": recipe_hash,
        "check": json.loads((out / "check.json").read_text()),
        "norms_float16": {"min": float(norms.min()), "max": float(norms.max())},
        "tokens_with_prefix": {"min": int(tokens.min()), "max": int(tokens.max()),
                               "median": float(np.median(tokens)),
                               "over_64": int((tokens > 64).sum())},
        "terrain_vectors": terrain_vectors,
        "embed_seconds": seconds, "runs": state["runs"],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    with open(out / "manifest.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(rows):
            f.write(json.dumps({"i": i, "text": r["text"], "source": r["source"],
                                "split": r["split"], "recipe_sha256": recipe_hash},
                               ensure_ascii=False) + "\n")
    print(json.dumps({k: manifest[k] for k in ("rows", "terrain_vectors", "tokens_with_prefix",
                                                "norms_float16", "embed_seconds")}, indent=1,
                     ensure_ascii=False))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["reference", "check", "run", "finish"])
    p.add_argument("--out", default=str(REPO / "dist/distil"))
    p.add_argument("--port-b", default=str(PORT_B))
    p.add_argument("--units", default="gpu", choices=["gpu", "ane", "cpu"])
    a = p.parse_args(argv)
    {"reference": cmd_reference, "check": cmd_check, "run": cmd_run, "finish": cmd_finish}[
        a.command](a)


if __name__ == "__main__":
    main()
