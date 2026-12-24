"""The candidate models (neural/models.json): their files, pinned, and where they live.

A model's files download from its repository at the pinned revision into
sources/models/<key>/, and each is checked against its sha256. An empty hash in models.json is
filled in from what arrived (`fetch --pin`), as `python3 -m terrain fetch --pin` does for the
datasets.
"""

import hashlib
import json
import os
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODELS_JSON = REPO / "neural" / "models.json"
DIR = REPO / "sources" / "models"


class ModelError(RuntimeError):
    pass


def load(path=MODELS_JSON):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(spec, path=MODELS_JSON):
    Path(path).write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def configuration(key, spec=None):
    """(configuration, model) for a configuration key."""
    spec = spec or load()
    if key not in spec["configurations"]:
        raise ModelError(f"{key}: no such configuration in neural/models.json")
    config = spec["configurations"][key]
    return config, spec["models"][config["model"]]


def model_dir(model_key, directory=DIR):
    return Path(directory) / model_key


def _download(url, path, log):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "kanji-terrain neural fetch"})
    with urllib.request.urlopen(request, timeout=300) as response, open(tmp, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done, step = 0, 1 << 28
        for chunk in iter(lambda: response.read(1 << 20), b""):
            out.write(chunk)
            done += len(chunk)
            if total > step and done // step != (done - len(chunk)) // step:
                log(f"  {path.name}: {done / 1e9:.2f} of {total / 1e9:.2f} GB")
    os.replace(tmp, path)


def fetch(keys=None, pin=False, spec_path=MODELS_JSON, directory=DIR, log=print):
    """Download every file of the named models (all, by default) that is missing, then check
    them all against models.json."""
    spec = load(spec_path)
    changed = False
    for key in keys or sorted(spec["models"]):
        model = spec["models"][key]
        for rel, digest in sorted(model["files"].items()):
            path = model_dir(key, directory) / rel
            if not path.exists():
                url = f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{rel}"
                log(f"{key}: downloading {rel}")
                _download(url, path, log)
            actual = sha256_file(path)
            if not digest:
                if not pin:
                    raise ModelError(f"{key}: {rel} has no sha256 in models.json; fetch --pin")
                model["files"][rel] = actual
                changed = True
                log(f"{key}: pinned {rel} at sha256 {actual}")
            elif actual != digest:
                raise ModelError(f"{key}: {rel} has sha256 {actual}, models.json says {digest}. "
                                 "Delete it and fetch again.")
        log(f"{key}: {model['repo']} @ {model['revision'][:12]} ok")
    if changed:
        save(spec, spec_path)
    return spec


def require(model_key, spec=None, directory=DIR):
    """The model's directory, every file present and matching its hash."""
    spec = spec or load()
    model = spec["models"][model_key]
    root = model_dir(model_key, directory)
    for rel, digest in model["files"].items():
        path = root / rel
        if not path.exists():
            raise ModelError(f"{model_key}: {rel} is missing; run: python -m neural fetch "
                             f"{model_key}")
        if not digest or sha256_file(path) != digest:
            raise ModelError(f"{model_key}: {rel} does not match models.json; fetch again")
    return root
