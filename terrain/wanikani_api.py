"""WaniKani subjects, fetched from WaniKani's API with the user's own read-only token (T5).

`fetch` refreshes a private cache of the subjects; `read` turns that cache into the same
`Subject`s the cache reader gives, with no network. The build reads only the cache, so a build
is repeatable offline, and a refresh that changes nothing the build reads gives the same
version (wanikani.content_sha256).

The token:
- comes from WANIKANI_API_TOKEN, or from a file the user names (WANIKANI_API_TOKEN_FILE or
  --token-file) that only its owner can read (mode 600);
- is sent to https://api.wanikani.com and nowhere else: every URL is checked before the request
  is made, and redirects are refused, since urllib would carry the Authorization header along;
- is never printed, logged, or written anywhere. `Token` hides it from repr and str, and
  nothing it touches is kept: the cache holds subjects and HTTP validators, never a header.
WaniKani's API has no way to say what a token may do, so a token with write permissions cannot
be refused here; README.md says how to make one with none.

What WaniKani asks (the API reference, "Best Practices", read 2026-09-26):
- Respect the subscription. /user is read on every refresh; `subscription.max_level_granted`
  (3 or 60) is the line, a `type` of `unknown` counts as free (as practice-sink's
  levelsGranted does), and only subjects at or below the line are fetched, kept or built.
- Cache subjects aggressively; ask with `updated_after`; send `If-None-Match` and
  `If-Modified-Since` from each URL's last `ETag` and `Last-Modified` (a 304 costs them almost
  nothing); keep under 60 requests a minute, waiting out a 429 until `RateLimit-Reset`.

The cache (sources/wanikani-api/, gitignored like the rest of sources/, mode 700) keeps, for
each subject, only the fields the build reads, plus `hidden_at` and `data_updated_at`: no
mnemonic, hint, context sentence or audio, so no WaniKani prose. Hidden subjects are fetched
(so a subject hidden since the last refresh is seen) and left out of the build, which is what a
fresh sync of the fork's cache holds: the fork asks for `hidden=false`.

The mapping into `Subject` follows the fork's SubjectData.toProto (WaniKaniAPI/Subject.swift),
with one departure (T5.1):
- meanings: `primary` makes a meaning primary, anything else secondary (`accepted_answer` is
  not read, as the fork does not read it); auxiliary meanings are `whitelist` or `blacklist`,
  and any other type is dropped;
- readings, only on kanji and vocabulary: a reading "None" is dropped, a type other than
  onyomi, kunyomi or nanori drops the reading, and no type stays untyped;
- components on kanji and vocabulary, amalgamations on radicals and kanji, visually similar
  ids on kanji;
- parts of speech with spaces as underscores, and の/な/い/する spelled out. **Every one is kept**,
  including those the fork does not know and drops ("verbal noun", "independent noun",
  "こそあど word", "オノマトペ" in 2026-09): the terrain says what WaniKani says. They are counted
  in `Cached.beyond_the_fork`, and the build's notes name them;
- a vocabulary with no readings left is kana vocabulary, as the cache reader decides.
"""

import json
import os
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import wanikani as wk

HOST = "api.wanikani.com"
BASE = f"https://{HOST}/v2/"
REVISION = "20170710"
REPO = Path(__file__).resolve().parent.parent
DEFAULT_DIR = REPO / "sources" / "wanikani-api"
CACHE_FORMAT = 1
TOKEN_ENV, TOKEN_FILE_ENV = "WANIKANI_API_TOKEN", "WANIKANI_API_TOKEN_FILE"
FREE_LEVELS, ALL_LEVELS = 3, 60

# What the cache keeps of each subject's `data`: what `subject` reads, and `hidden_at`.
KEPT = ("level", "characters", "meanings", "auxiliary_meanings", "readings",
        "component_subject_ids", "amalgamation_subject_ids", "visually_similar_subject_ids",
        "parts_of_speech", "hidden_at")
AUXILIARY_TYPES = {"whitelist": "auxiliary_whitelist", "blacklist": "blacklist"}
# The fork's names for WaniKani's parts of speech (proto.Vocabulary.PartOfSpeech), and the
# spellings it folds into them. A name outside these is kept as WaniKani spells it, underscored.
PARTS_OF_SPEECH = {name: name for name in wk.PARTS_OF_SPEECH.values() if name != "unknown"}
PARTS_OF_SPEECH.update({"の_adjective": "no_adjective", "な_adjective": "na_adjective",
                        "い_adjective": "i_adjective", "する_verb": "suru_verb"})
FORK_PARTS_OF_SPEECH = wk.FORK_PARTS_OF_SPEECH


class APIError(RuntimeError):
    pass


class TokenError(APIError):
    pass


class Token:
    """The token, kept out of every repr, str and format."""
    __slots__ = ("_value",)

    def __init__(self, value):
        self._value = value

    def header(self):
        return f"Bearer {self._value}"

    def __repr__(self):
        return "Token(hidden)"

    __str__ = __repr__


def load_token(path=None, environ=None):
    """The token from a file (the argument, or WANIKANI_API_TOKEN_FILE), or else from
    WANIKANI_API_TOKEN. A file anyone but its owner can read is refused, as ssh refuses a key."""
    environ = os.environ if environ is None else environ
    path = path or environ.get(TOKEN_FILE_ENV)
    if path:
        path = Path(path).expanduser()
        if not path.is_file():
            raise TokenError(f"no token file at {path}")
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise TokenError(f"{path} can be read by others (mode {mode:o}); chmod 600 it")
        value = path.read_text(encoding="utf-8").strip()
        where = str(path)
    else:
        value = environ.get(TOKEN_ENV, "").strip()
        where = TOKEN_ENV
    if not value:
        raise TokenError(f"no WaniKani token: set {TOKEN_ENV}, or name a file (mode 600) with "
                         f"{TOKEN_FILE_ENV} or --token-file. README.md says how to make a "
                         "read-only one.")
    if not value.isprintable() or any(c.isspace() for c in value):
        raise TokenError(f"the token in {where} is not one line of printable characters")
    return Token(value)


def levels_granted(subscription):
    """The subscription line: 60 for a paid account, else 3. An `unknown` type is free
    (WaniKani's reference); the same rule as practice-sink's levelsGranted."""
    if not subscription or subscription.get("type") == "unknown":
        return FREE_LEVELS
    return ALL_LEVELS if subscription.get("max_level_granted") == ALL_LEVELS else FREE_LEVELS


# --- HTTP ---------------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise APIError(f"WaniKani answered {code} with a redirect; not following it, since the "
                       "token would go with it")


_OPENER = urllib.request.build_opener(_NoRedirect)


def urllib_send(url, headers, timeout=60):
    """(status, headers, body) of one GET. 304 and error statuses are answers, not raises."""
    request = urllib.request.Request(url, headers=headers)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read()


def check_url(url):
    """Only https://api.wanikani.com/v2/... ever gets the token."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname != HOST or parts.port not in (None, 443) \
            or parts.username or parts.password or not parts.path.startswith("/v2/"):
        raise APIError(f"refusing to send the token to {parts.scheme}://{parts.hostname}"
                       f"{parts.path}: only {BASE} gets it")
    return url


class Client:
    """GETs against the API: the token, the revision, the conditional headers and the rate
    limit. `send` and `sleep` are replaced in tests."""

    def __init__(self, token, validators, send=urllib_send, sleep=time.sleep, now=time.time,
                 log=print):
        self.token, self.validators = token, validators
        self.send, self.sleep, self.now, self.log = send, sleep, now, log
        self.requests = 0

    def get(self, url, conditional=False):
        """(status, parsed JSON or None). Status is 200 or 304; anything else raises."""
        check_url(url)
        failures = 0
        while True:
            headers = {"Authorization": self.token.header(), "Wanikani-Revision": REVISION,
                       "User-Agent": "kanji-terrain",
                       "Accept": "application/json"}
            known = self.validators.get(url, {}) if conditional else {}
            if known.get("etag"):
                headers["If-None-Match"] = known["etag"]
            if known.get("last_modified"):
                headers["If-Modified-Since"] = known["last_modified"]
            status, response_headers, body = self.send(url, headers)
            self.requests += 1
            response_headers = {k.lower(): v for k, v in response_headers.items()}
            if status == 429 or (status >= 500 and failures < 3):
                failures += 1
                wait = self._reset_wait(response_headers) if status == 429 else 2 ** failures
                self.log(f"  WaniKani answered {status}; waiting {wait:.0f} s")
                self.sleep(wait)
                continue
            if status == 401:
                raise TokenError("WaniKani refused the token (401): is it current?")
            if status not in (200, 304):
                raise APIError(f"WaniKani answered {status} for {urllib.parse.urlsplit(url).path}")
            if response_headers.get("ratelimit-remaining") == "0":
                self.sleep(self._reset_wait(response_headers))
            if status == 304:
                return 304, None
            if conditional:
                self.validators[url] = {k: response_headers[h] for k, h in
                                        (("etag", "etag"), ("last_modified", "last-modified"))
                                        if response_headers.get(h)}
            return 200, json.loads(body)

    def _reset_wait(self, headers):
        try:
            return max(1.0, float(headers["ratelimit-reset"]) - self.now() + 1)
        except (KeyError, ValueError):
            return 60.0


# --- The cache ----------------------------------------------------------------------------

def _private_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + ".part")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    os.replace(tmp, path)


def _load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _kept(record):
    return {"object": record["object"], "data_updated_at": record["data_updated_at"],
            "data": {k: record["data"][k] for k in KEPT if k in record["data"]}}


def _subjects_url(levels, updated_after=None):
    query = [("levels", ",".join(str(n) for n in range(1, levels + 1)))] \
        if levels < ALL_LEVELS else []
    if updated_after:
        query.append(("updated_after", updated_after))
    return BASE + "subjects" + (f"?{urllib.parse.urlencode(query)}" if query else "")


def fetch(token, directory=DEFAULT_DIR, send=urllib_send, sleep=time.sleep, now=time.time,
          log=print):
    """Refresh the cache. Returns what changed: {"levels_granted", "updated_after", "changed",
    "full", "requests"}."""
    directory = Path(directory)
    cache_path, http_path = directory / "subjects.json", directory / "http.json"
    cache = _load(cache_path, None)
    validators = _load(http_path, {}) if cache is not None else {}
    client = Client(token, validators, send=send, sleep=sleep, now=now, log=log)

    status, user = client.get(BASE + "user", conditional=True)
    if status == 304:
        levels = cache["levels_granted"]
    else:
        levels = levels_granted(user["data"].get("subscription"))

    full = (cache is None or cache.get("format") != CACHE_FORMAT
            or cache.get("levels_granted") != levels)
    if full:
        if cache is not None and cache.get("levels_granted") != levels:
            log(f"the account's levels changed from {cache.get('levels_granted')} to {levels}: "
                "fetching every subject again")
        cache = {"format": CACHE_FORMAT, "levels_granted": levels, "updated_after": None,
                 "subjects": {}}
    url = _subjects_url(levels, cache["updated_after"])
    status, page = client.get(url, conditional=not full)
    changed = 0
    if status == 200:
        watermark = page.get("data_updated_at")
        while True:
            for record in page["data"]:
                if record["data"].get("level", 0) > levels:
                    continue  # the filter asked for none; never keep one
                cache["subjects"][str(record["id"])] = _kept(record)
                changed += 1
            next_url = (page.get("pages") or {}).get("next_url")
            if not next_url:
                break
            _, page = client.get(next_url)
        if watermark:
            cache["updated_after"] = watermark
    # Only the next refresh's two URLs can be asked again: /user, and the subjects updated
    # after the watermark (a new watermark's URL gets its validators when first asked).
    keep = {BASE + "user", _subjects_url(levels, cache["updated_after"])}
    for stale in [u for u in validators if u not in keep]:
        del validators[stale]
    _private_write(cache_path, cache)
    _private_write(http_path, validators)
    return {"levels_granted": levels, "updated_after": cache["updated_after"],
            "changed": changed, "full": full, "requests": client.requests,
            "subjects": len(cache["subjects"])}


# --- Reading the cache --------------------------------------------------------------------

def subject(sid, record, dropped=None, beyond_the_fork=None):
    """One cached API record as a Subject: what the fork's cache would decode to, plus the
    parts of speech the fork drops (T5.1), which are counted in `beyond_the_fork`."""
    dropped = dropped if dropped is not None else {}
    beyond_the_fork = beyond_the_fork if beyond_the_fork is not None else {}

    def drop(kind, value):
        dropped.setdefault(kind, []).append([sid, value])

    kind, data = record["object"], record["data"]
    if kind not in wk.SUBJECT_TYPES:
        raise APIError(f"subject {sid}: unknown object {kind!r}")
    meanings = [wk.Meaning(m["meaning"], "primary" if m.get("primary") else "secondary")
                for m in data.get("meanings") or ()]
    for m in data.get("auxiliary_meanings") or ():
        if m.get("type") in AUXILIARY_TYPES:
            meanings.append(wk.Meaning(m["meaning"], AUXILIARY_TYPES[m["type"]]))
        else:
            drop("auxiliary_meaning_type", m.get("type"))
    readings = []
    if kind in ("kanji", "vocabulary"):
        for r in data.get("readings") or ():
            if r["reading"] == "None":
                drop("reading_none", r["reading"])
                continue
            rtype = r.get("type")
            if rtype is not None and rtype not in wk.READING_TYPES.values():
                drop("reading_type", rtype)
                continue
            readings.append(wk.Reading(r["reading"], bool(r.get("primary")), rtype))
    parts = []
    if kind in ("vocabulary", "kana_vocabulary"):
        for p in data.get("parts_of_speech") or ():
            underscored = p.replace(" ", "_")
            name = PARTS_OF_SPEECH.get(underscored, underscored)
            if name not in FORK_PARTS_OF_SPEECH:
                beyond_the_fork.setdefault(name, []).append(sid)
            parts.append(name)
    stype = "kana_vocabulary" if kind == "vocabulary" and not readings else kind
    return wk.Subject(
        id=sid, type=stype, level=data["level"], characters=data.get("characters") or None,
        readings=tuple(readings), meanings=tuple(meanings),
        components=tuple(data.get("component_subject_ids") or ())
        if kind in ("kanji", "vocabulary") else (),
        amalgamations=tuple(data.get("amalgamation_subject_ids") or ())
        if kind in ("radical", "kanji") else (),
        visually_similar=tuple(data.get("visually_similar_subject_ids") or ())
        if kind == "kanji" else (),
        parts_of_speech=tuple(parts),
    )


@dataclass(frozen=True)
class Cached:
    """The cache, as the build's input and as a record of what was left out."""
    read: wk.Read
    hidden: dict  # id -> hidden_at: left out, as the fork's own sync leaves them out
    dropped: dict  # what the fork's mapping drops, by kind: [[subject id, value], ...]
    beyond_the_fork: dict  # part of speech the fork drops and the terrain keeps -> subject ids
    updated_at: dict  # id -> data_updated_at, for every subject in the cache
    levels: dict  # id -> level, for every subject in the cache


def load(directory=DEFAULT_DIR):
    """Read the cache: no network, no token."""
    directory = Path(directory)
    cache = _load(directory / "subjects.json", None)
    if cache is None:
        raise FileNotFoundError(f"no WaniKani API cache in {directory}: run "
                                "python3 -m terrain fetch-wanikani")
    if cache.get("format") != CACHE_FORMAT:
        raise APIError(f"{directory}: cache format {cache.get('format')}, expected "
                       f"{CACHE_FORMAT}; run python3 -m terrain fetch-wanikani")
    levels = cache["levels_granted"]
    subjects, hidden, dropped, beyond = [], {}, {}, {}
    for key in sorted(cache["subjects"], key=int):
        record = cache["subjects"][key]
        if record["data"].get("hidden_at"):
            hidden[int(key)] = record["data"]["hidden_at"]
        elif record["data"]["level"] <= levels:
            subjects.append(subject(int(key), record, dropped, beyond))
    read = wk.Read(subjects=subjects, rows=len(subjects),
                   content_sha256=wk.content_sha256(subjects), input="api",
                   path=str(directory), file_sha256=None,
                   updated_after=cache["updated_after"], levels_granted=levels)
    return Cached(read, hidden, dropped, beyond,
                  {int(k): r["data_updated_at"] for k, r in cache["subjects"].items()},
                  {int(k): r["data"]["level"] for k, r in cache["subjects"].items()})


def read(directory=DEFAULT_DIR):
    return load(directory).read


def report(result, cached, log=print):
    log(f"WaniKani: levels 1-{result['levels_granted']} granted; "
        + ("fetched every subject" if result["full"] else
           f"{result['changed']} subjects changed since the last fetch")
        + f" ({result['requests']} requests); {cached.read.rows} subjects to build, "
        f"{len(cached.hidden)} hidden; updated after {result['updated_after']}")
    for kind, items in sorted(cached.dropped.items()):
        log(f"  dropped as the fork drops them, {kind}: {len(items)}, e.g. {items[:3]}")
    for name, ids in sorted(cached.beyond_the_fork.items()):
        log(f"  kept, though the fork drops it: part of speech {name!r} on {len(ids)} words")


def main_fetch(token_file=None, directory=DEFAULT_DIR, log=print):
    try:
        token = load_token(token_file)
        result = fetch(token, directory, log=log)
    except (APIError, OSError) as e:  # OSError: the network (urllib.error.URLError)
        log(f"fetch-wanikani: {e}")
        return 2
    report(result, load(directory), log=log)
    return 0
