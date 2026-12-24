"""English Wiktionary's Japanese verb pairs: the pages that use Template:ja-vp.

{{ja-vp|1|2|3|4}} names a transitive (or active) verb (1) and its intransitive (or
mediopassive) partner (2), with their kana (3, 4) when the spellings alone are ambiguous, and
sometimes a causative (c, ck). It is the only open source found with transitivity partners in
it: JMdict tags each sense vt or vi but cross-references almost none of the pairs (SOURCES.md).

The wiki is live, so the source is pinned by revision: sources.lock.json lists the revision id
of every page, and `fetch` downloads exactly those revisions, which MediaWiki never changes.
`python3 -m terrain update-wiktionary` moves the pin to the pages' current revisions.
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://en.wiktionary.org/w/api.php"
USER_AGENT = "kanji-terrain/0.1 (offline build; reads Template:ja-vp uses, 50 revisions a request)"
BATCH = 50
PAUSE = 1.0  # seconds between requests: Wikimedia asks for serial, unhurried API use


def _get(params, api=API, attempts=6):
    """One API request, retried with backoff when the servers say so (429, 503, maxlag)."""
    url = api + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2",
                                                  maxlag="5"))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    delay = 5.0
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.load(response)
            if data.get("error", {}).get("code") != "maxlag":
                return data
            wait = delay
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == attempts - 1:
                raise
            wait = float(e.headers.get("Retry-After") or delay)
        time.sleep(min(wait, 120))
        delay *= 2
    raise RuntimeError("Wiktionary kept asking to wait; try again later")


def current_revisions(api=API):
    """{title: revid} for every main-namespace page that uses Template:ja-vp, as of now."""
    revisions, cont = {}, {}
    while True:
        d = _get(dict(action="query", generator="embeddedin", geititle="Template:ja-vp",
                      geinamespace=0, geilimit=500, prop="revisions", rvprop="ids", **cont), api)
        for page in d.get("query", {}).get("pages", []):
            if page.get("revisions"):
                revisions[page["title"]] = page["revisions"][0]["revid"]
        if "continue" not in d:
            return revisions
        cont = {k: v for k, v in d["continue"].items()}
        time.sleep(PAUSE)


def download_revisions(revids, api=API, pause=PAUSE):
    """The exact revisions named, as the snapshot file's bytes: canonical JSON, by revid."""
    pages = []
    ids = sorted(revids)
    for i in range(0, len(ids), BATCH):
        d = _get(dict(action="query", prop="revisions", rvprop="content|ids", rvslots="main",
                      revids="|".join(str(r) for r in ids[i:i + BATCH])), api)
        for page in d["query"]["pages"]:
            for rev in page["revisions"]:
                pages.append({"title": page["title"], "revid": rev["revid"],
                              "text": rev["slots"]["main"]["content"]})
        time.sleep(pause)
    if sorted(p["revid"] for p in pages) != ids:
        raise RuntimeError("Wiktionary did not return every pinned revision")
    pages.sort(key=lambda p: p["revid"])
    return (json.dumps({"api": api, "pages": pages}, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf-8")


def japanese_section(text):
    start = text.find("==Japanese==")
    if start < 0:
        return ""
    rest = re.search(r"\n==[^=]", text[start + len("==Japanese=="):])
    return text[start:start + len("==Japanese==") + rest.start()] if rest else text[start:]


def verb_pairs(snapshot):
    """Every {{ja-vp}} in the Japanese sections of a snapshot: (transitive, intransitive,
    transitive kana, intransitive kana, page title, revid), sorted, unique. A kana is "" when
    the template does not give one."""
    found = set()
    for page in snapshot["pages"]:
        for match in re.finditer(r"\{\{ja-vp\|([^{}]*)\}\}", japanese_section(page["text"])):
            positional = []
            for part in match.group(1).split("|"):
                if "=" not in part:
                    positional.append(part.strip())
            positional += [""] * 4
            transitive, intransitive, t_kana, i_kana = positional[:4]
            if transitive and intransitive:
                found.add((transitive, intransitive, t_kana, i_kana, page["title"],
                           page["revid"]))
    return sorted(found)
