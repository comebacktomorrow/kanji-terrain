"""Public datasets the build reads, pinned (BRIEF.md §5).

sources.lock.json names each one: where it comes from, the file, its version and the sha256 of
the file. `python3 -m terrain fetch` downloads what is missing into sources/ (gitignored) and
checks every file against its hash; the build checks again before it reads one.

Three kinds of entry. A release (the default) has a `url` to a versioned file. A
`mediawiki_revisions` entry has an `api` and the `revids` of the exact page revisions, which
MediaWiki never changes, so a live wiki is pinned as firmly as a release. An entry with a
`made_by` is made here, by a tool outside the build, which writes its entry: T4a's meaning
vectors (kind `model_output`: `python -m neural embed`, neural/README.md) and T7's atlas (kind
`made`: `python -m atlas cut`, atlas/README.md). Such a file cannot be downloaded from where it
came, since it is private (WaniKani-derived). To back one up, attach it to a GitHub release of a
private repository of your own and add `release` (the tag) and `repository` (owner/name) to its
entry: `fetch` then downloads it with `gh`. Without them, `fetch` can only check it.

Entries with a `made_by` are yours alone, so they live in made.lock.json beside sources.lock.json,
which git ignores (it may be a link to a file you keep elsewhere). load_lock reads the two as one,
and save_lock writes each entry to its own file. A new checkout has none: the first build makes the
vectors, and builds without an atlas until you cut one.

A new version is a deliberate edit to the lock (a new URL, file and version, and no hash), then
`fetch --pin`, which records the hash of what arrived. For Wiktionary, `update-wiktionary` does
the edit.
"""

import hashlib
import json
import os
import subprocess
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOCK = REPO / "sources.lock.json"
DIR = REPO / "sources"
MADE = "made.lock.json"  # beside the lock


class SourceError(RuntimeError):
    pass


def load_lock(path=LOCK):
    """The public datasets' pins and, where there are any, those of the files made here."""
    path = Path(path)
    lock = json.loads(path.read_text(encoding="utf-8"))
    made = path.with_name(MADE)
    if made.exists():
        lock["sources"].update(json.loads(made.read_text(encoding="utf-8"))["sources"])
    return lock


def _write_lock(lock, path):
    path.write_text(json.dumps(lock, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def save_lock(lock, path=LOCK):
    path = Path(path)
    made = {k: e for k, e in lock["sources"].items() if e.get("made_by")}
    public = {k: e for k, e in lock["sources"].items() if k not in made}
    _write_lock({**lock, "sources": public}, path)
    if made or path.with_name(MADE).exists():
        _write_lock({"about": "Files made here from WaniKani's data, pinned by sha256 "
                              "(terrain/sources.py). Private: never commit it.",
                     "sources": made}, path.with_name(MADE))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url, path):
    tmp = path.with_name(path.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "kanji-terrain fetch"})
    with urllib.request.urlopen(request, timeout=120) as response, open(tmp, "wb") as out:
        for chunk in iter(lambda: response.read(1 << 20), b""):
            out.write(chunk)
    os.replace(tmp, path)


def _from_release(entry, path):
    """A made file from the release its owner backed it up on, with `gh`."""
    if not entry.get("repository"):
        raise SourceError(f"{path.name}: its entry names a release but no repository")
    subprocess.run(["gh", "release", "download", entry["release"], "--repo", entry["repository"],
                    "--pattern", path.name, "--dir", str(path.parent), "--clobber"], check=True)


def _retrieve(entry, path):
    if entry.get("release"):
        _from_release(entry, path)
    elif entry.get("kind") == "mediawiki_revisions":
        from . import wiktionary
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(wiktionary.download_revisions(entry["revids"], api=entry["api"]))
        os.replace(tmp, path)
    else:
        _download(entry["url"], path)


def fetch(pin=False, lock_path=LOCK, directory=DIR, log=print):
    """Download every locked source that is missing, then check them all. With `pin`, record
    the hash of any entry that has none yet; without it, such an entry is an error."""
    lock = load_lock(lock_path)
    directory = Path(directory)
    directory.mkdir(exist_ok=True)
    changed = False
    for key in sorted(lock["sources"]):
        entry = lock["sources"][key]
        path = directory / entry["file"]
        if not path.exists() and entry.get("made_by") and not entry.get("release"):
            log(f"{key}: {entry['file']} is missing. It is made, not downloaded: "
                f"{entry['made_by']} (neural/README.md, atlas/README.md)")
            continue
        if not path.exists():
            where = entry.get("url") or entry.get("api") or f"release {entry['release']}"
            log(f"{key}: downloading {where}")
            _retrieve(entry, path)
        digest = sha256_file(path)
        if not entry.get("sha256"):
            if not pin:
                raise SourceError(f"{key}: no sha256 in the lock; run fetch --pin to record one")
            entry["sha256"] = digest
            changed = True
            log(f"{key}: pinned {entry['version']} at sha256 {digest}")
        elif digest != entry["sha256"]:
            raise SourceError(f"{key}: {path.name} has sha256 {digest}, the lock says "
                              f"{entry['sha256']}. Delete it and fetch again, or re-pin.")
        else:
            log(f"{key}: {entry['version']} ok")
    if changed:
        save_lock(lock, lock_path)
    return lock


def update_wiktionary(lock_path=LOCK, directory=DIR, log=print, today=None):
    """Move the Wiktionary pin to the current revisions of every page using Template:ja-vp."""
    import datetime
    from . import wiktionary
    lock = load_lock(lock_path)
    revisions = wiktionary.current_revisions()
    day = today or datetime.date.today().isoformat()
    entry = lock["sources"].setdefault("wiktionary", {})
    entry.update({
        "kind": "mediawiki_revisions",
        "api": wiktionary.API,
        "file": f"wiktionary-ja-vp-{day}.json",
        "name": "English Wiktionary: the Japanese entries that use Template:ja-vp (verb pairs)",
        "version": f"{day}: {len(revisions)} pages, newest revision {max(revisions.values())}",
        "revids": sorted(revisions.values()),
        "licence": "CC BY-SA 4.0 (Wiktionary's text licence)",
        "licence_checked": "2026-09-24",
        "redistributable": True,
        "sha256": "",
    })
    save_lock(lock, lock_path)
    log(f"wiktionary: pinned to {len(revisions)} page revisions; fetching them")
    return fetch(pin=True, lock_path=lock_path, directory=directory, log=log)


def require(key, lock=None, directory=DIR):
    """The path of a locked source, checked against its hash. Returns (path, lock entry)."""
    lock = lock or load_lock()
    if key not in lock["sources"]:
        raise SourceError(f"{key} is not pinned: a public dataset is in sources.lock.json, and a "
                          f"file made here in {MADE} (neural/README.md, atlas/README.md)")
    entry = lock["sources"][key]
    path = Path(directory) / entry["file"]
    if not path.exists():
        how = entry.get("made_by") or "python3 -m terrain fetch"
        raise SourceError(f"{key}: {path} is missing; run {how}")
    if sha256_file(path) != entry.get("sha256"):
        raise SourceError(f"{key}: {path.name} does not match the lock; run python3 -m terrain "
                          "fetch")
    return path, entry
