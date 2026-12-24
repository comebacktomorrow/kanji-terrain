"""The API's subjects against the fork's cache, and a build of each: T5's acceptance test, kept
as a diagnostic now that the API is the input and the cache is deprecated (T5.1).

Every subject is compared as the build reads it (wanikani.Subject), and every difference is
explained or reported as unexplained:
- `parts_of_speech_the_fork_drops`: the API's subject has parts of speech the fork does not
  know, which the fork drops and so the cache never holds (T5.1), and differs in nothing else;
- `edited_since_the_cache`: in both, different, and the API says WaniKani changed it after the
  cache's watermark (its `sync.subjects_updated_after`), so the cache is older, not wrong;
- `new_since_the_cache`: only in the API, and changed after the watermark;
- `hidden_by_wanikani`: only in the cache, and the API says it is hidden, which the fork's sync
  never removes from a cache that already has it;
- `above_the_subscription_line`: only in the cache, above the account's levels;
- `unexplained`: anything else. A field the API names differently, or a mapping that differs
  from the fork's, shows up here, and is the reason for the test.
With `out`, both inputs are built there and the builds are diffed (terrain diff).
"""

import dataclasses
from datetime import datetime
from pathlib import Path

from . import wanikani, wanikani_api


def _instant(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None


def _fields(a, b):
    return [f.name for f in dataclasses.fields(a) if getattr(a, f.name) != getattr(b, f.name)]


def compare(cache_read, cached):
    """{kind: [(subject id, detail)]} for every difference between the two inputs."""
    watermark = _instant(cache_read.updated_after)
    by_cache = {s.id: s for s in cache_read.subjects}
    by_api = {s.id: s for s in cached.read.subjects}

    def after_cache(sid):
        stamp = _instant(cached.updated_at.get(sid))
        return bool(watermark and stamp and stamp > watermark)

    found = {}

    def add(kind, sid, detail):
        found.setdefault(kind, []).append((sid, detail))

    for sid in sorted(by_cache.keys() | by_api.keys()):
        c, a = by_cache.get(sid), by_api.get(sid)
        if c and a:
            as_the_fork = dataclasses.replace(a, parts_of_speech=tuple(
                p for p in a.parts_of_speech if p in wanikani.FORK_PARTS_OF_SPEECH))
            if c != a and c == as_the_fork:
                add("parts_of_speech_the_fork_drops", sid, {
                    "characters": a.characters,
                    "kept": [p for p in a.parts_of_speech if p not in as_the_fork.parts_of_speech]})
            elif c != as_the_fork:  # judged as the fork would read the API's record
                detail = {f: [getattr(c, f), getattr(as_the_fork, f)]
                          for f in _fields(c, as_the_fork)}
                add("edited_since_the_cache" if after_cache(sid) else "unexplained", sid,
                    {"characters": a.characters, "differs": detail,
                     "updated_at": cached.updated_at.get(sid)})
        elif c:
            if sid in cached.hidden:
                add("hidden_by_wanikani", sid, {"characters": c.characters,
                                                "hidden_at": cached.hidden[sid]})
            elif cached.levels.get(sid, c.level) > cached.read.levels_granted:
                add("above_the_subscription_line", sid, {"characters": c.characters,
                                                         "level": c.level})
            else:
                add("unexplained", sid, {"characters": c.characters, "only_in": "cache"})
        else:
            add("new_since_the_cache" if after_cache(sid) else "unexplained", sid,
                {"characters": a.characters, "only_in": "api",
                 "updated_at": cached.updated_at.get(sid)})
    return found


def _show(value):
    if isinstance(value, (list, tuple)) and value and dataclasses.is_dataclass(value[0]):
        return [tuple(dataclasses.astuple(v)) for v in value]
    return value


def main(cache_path, api_dir, out=None, log=print):
    cache_read = wanikani.read_cache(Path(cache_path).expanduser())
    cached = wanikani_api.load(api_dir)
    log(f"cache: {cache_read.rows} subjects, watermark {cache_read.updated_after}")
    log(f"API:   {cached.read.rows} subjects (levels 1-{cached.read.levels_granted}), "
        f"{len(cached.hidden)} hidden, watermark {cached.read.updated_after}")
    same = cache_read.content_sha256 == cached.read.content_sha256
    log("the build reads the same subjects from both" if same else
        "the build reads different subjects:")
    found = compare(cache_read, cached)
    for kind in ("parts_of_speech_the_fork_drops", "edited_since_the_cache",
                 "new_since_the_cache", "hidden_by_wanikani", "above_the_subscription_line",
                 "unexplained"):
        items = found.get(kind, [])
        if not items:
            continue
        log(f"  {kind}: {len(items)}")
        shown = 5 if kind == "parts_of_speech_the_fork_drops" else 50
        for sid, detail in items[:shown]:
            differs = detail.get("differs")
            if differs:
                detail = dict(detail, differs={f: [_show(x) for x in v]
                                               for f, v in differs.items()})
            log(f"    {sid} {detail}")
        if len(items) > shown:
            log(f"    ... and {len(items) - shown} more")
    for kind, items in sorted(cached.dropped.items()):
        log(f"  dropped from the API's records as the fork drops them, {kind}: {len(items)}, "
            f"e.g. {items[:5]}")
    if out:
        from . import build, diff
        out = Path(out)
        inputs = build.load_inputs()
        old, _ = build.build(cache_path, out / "cache", inputs=inputs)
        new, _ = build.build(out_dir=out / "api", inputs=inputs, api=api_dir)
        log(f"built {old} and {new}")
        log(diff.report(old, new))
    return 1 if found.get("unexplained") else 0
