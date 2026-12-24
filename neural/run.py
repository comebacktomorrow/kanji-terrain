"""The run that makes T4a's vectors file, and the check that repeats it.

`embed` embeds every distinct meaning in the answer lists (the strings the terrain file's
`subject_meaning.normalized` holds), from the fork's cache or from the WaniKani API's (T5),
writes the vectors file into sources/, and records it in sources.lock.json as a
`model_output`, with its sha256: from then on the build reads it like any other pinned source.
The file is named by its recipe and its input, so the same run gives the same name; a new
model, runtime or meaning list gives a new file and a new terrain version.

It is incremental (T5.5). Where the list is the one the pinned file already has, nothing is
done. Otherwise the vectors of the strings the pinned file already has are copied from it, when
it was made by the same recipe, and only the new strings are embedded. That gives the same file
a full run would: each string is embedded alone, and `verify` shows the runtime gives the same
bits every time. The neighbour lists are computed again over the whole list, which takes
seconds. A string WaniKani dropped makes a new file too, so that the file is always a function
of the list and the recipe, and never of the order the lists came in.

`verify` embeds a sample of a vectors file's strings again and compares them with the stored
vectors, bit for bit.
"""

import hashlib
import json
import random
from pathlib import Path

import numpy as np

from terrain import sources, wanikani, wanikani_api
from terrain.text import MEANING_RULE, normalize_meaning

from . import benchmark, models, vectors
from .embedder import Embedder

KEY = "meaning_vectors"


def meanings(cache=None, api=None):
    """Every distinct meaning in the answer lists, normalized by the meaning rule: from the
    WaniKani API's cache with `api` (a directory), else from the fork's cache."""
    read = (wanikani_api.read(Path(api).expanduser()) if api
            else wanikani.read_cache(Path(cache).expanduser()))
    return sorted({normalize_meaning(m.text) for s in read.subjects for m in s.meanings})


def chosen():
    """The configuration the benchmark chose (neural/benchmark.json)."""
    return json.loads(benchmark.RESULTS.read_text(encoding="utf-8"))["chosen"]


def _pinned(lock):
    """(path, entry) of the vectors file the lock pins, or (None, None)."""
    entry = lock["sources"].get(KEY)
    if not entry:
        return None, None
    path = sources.DIR / entry["file"]
    if not path.exists() or models.sha256_file(path) != entry.get("sha256"):
        return None, entry
    return path, entry


def calibration(config_key):
    """The benchmark's numbers for this configuration (neural/benchmark.json)."""
    results = json.loads(benchmark.RESULTS.read_text(encoding="utf-8"))
    found = [r for r in results["results"] if r["configuration"] == config_key]
    if not found:
        raise models.ModelError(f"{config_key} is not in neural/benchmark.json; benchmark it")
    return {"chosen_by_benchmark": results["chosen"] == config_key, "seed": results["seed"],
            "inputs": results["info"], **found[0]}


def embed(config_key, cache=None, api=None, log=print):
    texts = meanings(cache, api)
    embedder = Embedder(config_key)
    recipe = embedder.recipe
    identity = vectors.canonical({"recipe": recipe, "input": vectors.texts_digest(texts),
                                  "meaning_rule": MEANING_RULE})
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    path = sources.DIR / f"meaning-vectors-{config_key}-{digest}.sqlite"
    pinned, _ = _pinned(sources.load_lock())
    if pinned == path:
        log(f"{config_key}: the pinned {path.name} already has these {len(texts)} meanings; "
            "nothing to embed")
        return path
    known = {}
    if pinned:
        meta, old_texts, old = vectors.read_vectors(pinned)
        if meta["recipe"] == recipe and meta["input"]["meaning_rule"] == MEANING_RULE:
            known = {t: old[i] for i, t in enumerate(old_texts)}
        else:
            log(f"{config_key}: the pinned {pinned.name} was made by another recipe or rule; "
                "embedding everything")
    new = [t for t in texts if t not in known]
    log(f"{config_key}: {len(texts)} meanings, {len(texts) - len(new)} already embedded, "
        f"{len(new)} to embed, {len(set(known) - set(texts))} no longer listed")
    fresh = embedder.embed_all(new, log=log)
    matrix = np.empty((len(texts), recipe["dimensions"]), dtype=np.float32)
    position = {t: i for i, t in enumerate(new)}
    for i, t in enumerate(texts):
        matrix[i] = known[t] if t in known else fresh[position[t]]
    vectors.write(path, config_key, recipe, texts, matrix, calibration(config_key), MEANING_RULE)
    sha = models.sha256_file(path)
    model = embedder.model
    lock = sources.load_lock()
    lock["sources"][KEY] = {
        "kind": "model_output",
        "made_by": f"neural/.venv/bin/python -m neural embed {config_key}",
        "file": path.name,
        "name": f"Vectors of every meaning in WaniKani's answer lists, by {model['name']}",
        "version": f"{config_key} @ {model['revision'][:12]}, {len(texts)} meanings, "
                   f"recipe {digest}",
        "sha256": sha,
        "licence": "Derived from WaniKani's meanings, so private, like the terrain file. The "
                   f"model is {model['repo']} at {model['revision'][:12]}"
                   + (f", a conversion of {model['base_model']['repo']} at "
                      f"{model['base_model']['revision'][:12]}" if model.get("base_model") else "")
                   + f". Its licence: {model['licence']}.",
        "licence_checked": model["licence_checked"],
        "redistributable": False,
    }
    sources.save_lock(lock)
    log(f"{config_key}: wrote {path.name} (sha256 {sha[:16]}) and pinned it as {KEY}")
    return path


def verify(path, count=500, log=print):
    """Embed `count` of the file's strings again; 0 if every vector comes back bit for bit."""
    meta, texts, stored = vectors.read_vectors(path)
    embedder = Embedder(meta["configuration"])
    differs = {k: (meta["recipe"].get(k), v) for k, v in embedder.recipe.items()
               if meta["recipe"].get(k) != v}
    for k, (was, now) in sorted(differs.items()):
        log(f"recipe differs: {k}: {was} -> {now}")
    sample = sorted(random.Random(20260925).sample(range(len(texts)), min(count, len(texts))))
    again = np.stack([embedder.embed(texts[i]) for i in sample])
    same = int((again == stored[sample]).all(axis=1).sum())
    worst = float((again * stored[sample]).sum(axis=1).min())
    log(f"{len(sample)} of {len(texts)} strings embedded again: {same} bit for bit, lowest "
        f"cosine {worst:.9f}, largest difference {float(np.abs(again - stored[sample]).max()):.3g}")
    return 0 if same == len(sample) else 1
