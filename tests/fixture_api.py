"""A stand-in for WaniKani's API, for the T5 tests: the hand-built subjects as API records, and
a fake server that pages, filters, answers conditionally and rate-limits as WaniKani's reference
says the real one does. No network, and no WaniKani prose: the one "mnemonic" is a canary.
"""

import json
import urllib.parse

from terrain import wanikani_api

# A made-up token, in WaniKani's shape. It must never be written anywhere.
TOKEN = "4c1d2e3f-0000-4bad-8bad-canary0token1"
PROSE_CANARY = "CANARY PROSE: a mnemonic the cache must never keep"


def record(subject, updated_at="2026-09-01T00:00:00.000000Z", hidden_at=None, **data):
    """The API's record of a Subject: the inverse of wanikani_api.subject for everything the
    fork keeps, plus fields the build never reads."""
    kind = subject.type
    body = {
        "level": subject.level, "characters": subject.characters,
        "slug": subject.characters or f"image-{subject.id}", "hidden_at": hidden_at,
        "meaning_mnemonic": PROSE_CANARY, "lesson_position": 0,
        "meanings": [{"meaning": m.text, "primary": m.type == "primary", "accepted_answer": True}
                     for m in subject.meanings if m.type in ("primary", "secondary")],
        "auxiliary_meanings": [{"meaning": m.text, "type": {"auxiliary_whitelist": "whitelist",
                                                            "blacklist": "blacklist"}[m.type]}
                               for m in subject.meanings
                               if m.type in ("auxiliary_whitelist", "blacklist")],
    }
    if kind in ("kanji", "vocabulary"):
        body["readings"] = [dict({"reading": r.text, "primary": r.primary,
                                  "accepted_answer": True}, **({"type": r.type} if r.type else {}))
                            for r in subject.readings]
        body["component_subject_ids"] = list(subject.components)
    if kind in ("radical", "kanji"):
        body["amalgamation_subject_ids"] = list(subject.amalgamations)
    if kind == "kanji":
        body["visually_similar_subject_ids"] = list(subject.visually_similar)
    if kind in ("vocabulary", "kana_vocabulary"):
        body["parts_of_speech"] = [p.replace("_", " ") for p in subject.parts_of_speech]
        body["context_sentences"] = [{"en": PROSE_CANARY, "ja": PROSE_CANARY}]
    body.update(data)
    return {"id": subject.id, "object": kind, "url": f"{wanikani_api.BASE}subjects/{subject.id}",
            "data_updated_at": updated_at, "data": body}


def _stamp(record):
    return record["data_updated_at"]


class FakeWaniKani:
    """`send(url, headers)` as wanikani_api.Client calls it. Keeps every request it got."""

    def __init__(self, records, subscription=None, per_page=3, now=1_800_000_000.0):
        self.records = {r["id"]: r for r in records}
        self.subscription = subscription or {"active": True, "type": "lifetime",
                                             "max_level_granted": 60, "period_ends_at": None}
        self.per_page = per_page
        self.now = now
        self.requests = []  # (url, headers)
        self.rate_limited = 0  # answer this many requests with 429 first
        self.user_updated_at = "2026-09-01T00:00:00.000000Z"
        self.next_url_host = wanikani_api.HOST

    def edit(self, record):
        self.records[record["id"]] = record

    def _conditional(self, headers, etag, modified):
        if "If-None-Match" in headers:  # RFC 9110: then If-Modified-Since is ignored
            return headers["If-None-Match"] == etag
        return headers.get("If-Modified-Since") == modified

    def __call__(self, url, headers):
        self.requests.append((url, dict(headers)))
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 401, {}, b'{"error": "Unauthorized. Nice try.", "code": 401}'
        if self.rate_limited:
            self.rate_limited -= 1
            return 429, {"RateLimit-Reset": str(int(self.now) + 30)}, b"Rate Limit Exceeded"
        parts = urllib.parse.urlsplit(url)
        query = dict(urllib.parse.parse_qsl(parts.query))
        if parts.path == "/v2/user":
            etag = f'W/"user-{self.user_updated_at}-{json.dumps(self.subscription, sort_keys=True)}"'
            body = {"object": "user", "data_updated_at": self.user_updated_at,
                    "data": {"username": "someone", "level": 5,
                             "subscription": self.subscription}}
            return self._answer(headers, etag, self.user_updated_at, body)
        if parts.path == "/v2/subjects":
            chosen = sorted(self.records.values(), key=lambda r: r["id"])
            if "levels" in query:
                levels = {int(n) for n in query["levels"].split(",")}
                chosen = [r for r in chosen if r["data"]["level"] in levels]
            if "updated_after" in query:
                chosen = [r for r in chosen if _stamp(r) > query["updated_after"]]
            watermark = max((_stamp(r) for r in chosen), default=None)
            start = int(query.pop("page_after_id", 0))
            page = [r for r in chosen if r["id"] > start][:self.per_page]
            more = [r for r in chosen if r["id"] > start][self.per_page:]
            next_url = None
            if more:
                next_url = (f"https://{self.next_url_host}/v2/subjects?"
                            + urllib.parse.urlencode(dict(query, page_after_id=page[-1]["id"])))
            body = {"object": "collection", "url": url, "total_count": len(chosen),
                    "data_updated_at": watermark,
                    "pages": {"next_url": next_url, "previous_url": None,
                              "per_page": self.per_page},
                    "data": page}
            etag = f'W/"{url}-{watermark}-{len(chosen)}"'
            return self._answer(headers, etag, watermark or "never", body)
        return 404, {}, b'{"error": "Not found", "code": 404}'

    def _answer(self, headers, etag, stamp, body):
        modified = f"as of {stamp}"  # stands in for an HTTP date: only equality matters here
        response = {"ETag": etag, "Last-Modified": modified, "RateLimit-Remaining": "59",
                    "RateLimit-Reset": str(int(self.now) + 60)}
        if self._conditional(headers, etag, modified):
            return 304, response, b""
        return 200, response, json.dumps(body).encode()
