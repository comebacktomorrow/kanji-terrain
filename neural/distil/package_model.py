"""Gets an on-device meaning model ready to send to the sink, which hands it to paired phones
(practice-sink src/meaningmodels.js, GET /v1/meaning-models). Two kinds:

  student   a directory coreml.py wrote (the distilled small model)
  qwen      the stock Qwen3-Embedding port (NomaDamas, port B): its one-function 64-token Core ML
            package, its bf16 token table and its tokenizer, with the terrain's prefix

Adds to the directory's manifest.json: every file with its size and sha256, and a self-test, a
few strings with the vector the phone's copy must reproduce (cosine `selftest_min` or better),
so a broken download or compile is caught on the phone. The strings are ordinary English chosen
here, and their vectors are computed here: nothing comes from WaniKani or the terrain file.
Refuses a manifest that names a path on this machine. Writes nothing outside --out.

    neural/.venv/bin/python neural/distil/package_model.py student dist/distil/models/bge-small-v2
    neural/.venv/bin/python neural/distil/package_model.py qwen dist/distil/models/qwen3-port-b \
        --package ~/tmp/qwen3-timing-app/models/Qwen3Embed64plain.mlpackage \
        --port ~/tmp/qwen3-port-test/downloads/B
"""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SELFTEST = ["garden hose", "to butter toast", "squeaky hinge", "a slightly burnt pancake"]
PREFIX = ("Instruct: Given an English word or short phrase, retrieve English words and phrases "
          "that mean the same or nearly the same\nQuery:")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def file_list(root):
    files = []
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.name != "manifest.json" and not f.name.startswith("."):
            files.append({"path": str(f.relative_to(root)), "size": f.stat().st_size,
                          "sha256": sha256(f)})
    return files


def student(out):
    sys.path.insert(0, str(HERE))
    import torch
    from coreml import PlainBert, encode, source_name
    from student import Student, load_tokenizer
    manifest = json.loads((out / "manifest.json").read_text())
    src = REPO / (manifest.get("source") or "nonexistent")
    if (src / "student.json").exists():  # an older coreml.py wrote the whole path
        manifest["source"] = source_name(src)
    if not (src / "student.json").exists():
        raise SystemExit("the manifest names no source student directory (coreml.py --out writes it)")
    model = PlainBert(Student.load(src, "cpu").float().eval()).eval()
    tok = load_tokenizer(src)
    tests = []
    for t in SELFTEST:
        x, m = encode(tok, t)
        with torch.no_grad():
            v = model(torch.from_numpy(x), torch.from_numpy(m))[0].numpy()
        tests.append({"text": t, "vector": [round(float(a), 6) for a in v]})
    return manifest, tests, 0.995


def qwen(out, package, port):
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "Qwen3Embed64.mlpackage"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(package, dest)
    for f in ("embeddings.bf16", "tokenizer.json"):
        shutil.copy(Path(port) / f, out / f)
    rows, dims = json.loads((Path(port) / "manifest.json").read_text())["token_table"]["shape"]
    # The self-test vectors are stock Qwen's own, by the ONNX pipeline the terrain uses.
    sys.path.insert(0, str(REPO))
    from neural.embedder import Embedder
    stock = Embedder("qwen3-embedding-0.6b-instruct")
    tests = [{"text": t, "vector": [round(float(a), 6) for a in stock.embed(t)]} for t in SELFTEST]
    manifest = {
        "kind": "qwen", "name": out.name, "format": "meaning_model_v1",
        "model": dest.name, "tokenizer": "tokenizer.json", "tokenizer_kind": "bpe",
        "prefix": PREFIX, "tokens": 64, "slots": 8, "dims": dims,
        "inputs": ["inputs_embeds", "causal_bias", "pool"], "output": "embedding",
        "table": {"file": "embeddings.bf16", "rows": rows, "dims": dims, "dtype": "bf16le"},
        "unit_length": True, "space": "qwen3-embedding-0.6b-instruct",
        "label_version": "meaning_labels_v5",
        "source": "NomaDamas/qwen3-embedding-0.6b-ane (Apache 2.0), one-function 64-token package",
    }
    return manifest, tests, 0.99


def require_no_local_path(manifest):
    text = json.dumps(manifest)
    for root in (str(Path.home()), "/Users/", "/home/"):
        if root in text:
            raise SystemExit(f"the manifest names a path on this machine ({root}...)")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["student", "qwen"])
    p.add_argument("out")
    p.add_argument("--package")
    p.add_argument("--port")
    a = p.parse_args(argv)
    out = Path(a.out).expanduser()
    if a.kind == "student":
        manifest, tests, floor = student(out)
    else:
        manifest, tests, floor = qwen(out, Path(a.package).expanduser(), Path(a.port).expanduser())
    manifest["selftest"] = tests
    manifest["selftest_min"] = floor
    manifest["files"] = file_list(out)
    manifest["bytes"] = sum(f["size"] for f in manifest["files"])
    require_no_local_path(manifest)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"{out.name}: {len(manifest['files'])} files, {manifest['bytes'] / 2**20:.1f} MB, "
          f"{len(tests)} self-test strings")


if __name__ == "__main__":
    main()
