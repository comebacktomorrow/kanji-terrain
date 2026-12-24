"""T5: WaniKani's API as the build's input (terrain/wanikani_api.py), against a fake server."""

import dataclasses
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from terrain import build, compare, wanikani, wanikani_api
from terrain.wanikani import Meaning, Reading, Subject
from tests import fixture_api, fixture_sources, fixture_subjects
from tests.fixture_api import TOKEN, FakeWaniKani, record
from tests.support import make_cache

W1, W2 = "2026-09-01T00:00:00.000000Z", "2026-09-24T10:00:00.000000Z"


def token():
    return wanikani_api.Token(TOKEN)


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dir = self.root / "api"
        self.slept, self.logged = [], []

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, server):
        return wanikani_api.fetch(token(), self.dir, send=server, sleep=self.slept.append,
                                  now=lambda: server.now, log=self.logged.append)

    def every_written_byte(self):
        return b"".join(p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file())


class TheMapping(unittest.TestCase):
    """Every hand-built subject survives the trip through an API record, as the fork maps it."""

    def test_the_api_gives_the_same_subjects_as_the_cache(self):
        subjects = fixture_subjects.everything()
        mapped = [wanikani_api.subject(s.id, record(s)) for s in subjects]
        self.assertEqual(mapped, subjects)
        self.assertEqual(wanikani.content_sha256(mapped), wanikani.content_sha256(subjects))

    def test_what_the_fork_drops_is_dropped(self):
        word = Subject(id=9, type="vocabulary", level=1, characters="例",
                       readings=(Reading("れい", True, None),), meanings=(Meaning("Example",
                                                                                   "primary"),))
        r = record(word, auxiliary_meanings=[{"meaning": "Instance", "type": "whitelist"},
                                             {"meaning": "Odd", "type": "somethingelse"}],
                   parts_of_speech=["な adjective", "する verb", "godan verb"])
        r["data"]["readings"].append({"reading": "None", "primary": False,
                                      "accepted_answer": False})
        dropped = {}
        s = wanikani_api.subject(9, r, dropped)
        self.assertEqual([(m.text, m.type) for m in s.meanings],
                         [("Example", "primary"), ("Instance", "auxiliary_whitelist")])
        self.assertEqual(s.parts_of_speech, ("na_adjective", "suru_verb", "godan_verb"))
        self.assertEqual([r.text for r in s.readings], ["れい"])
        self.assertEqual(dropped, {"auxiliary_meaning_type": [[9, "somethingelse"]],
                                   "reading_none": [[9, "None"]]})

    def test_every_part_of_speech_is_kept_even_those_the_fork_drops(self):
        """T5.1: the terrain says what WaniKani says. The four the fork lacks, as of 2026-09."""
        word = Subject(id=9, type="vocabulary", level=1, characters="例",
                       readings=(Reading("れい", True, None),),
                       meanings=(Meaning("Example", "primary"),))
        r = record(word, parts_of_speech=["noun", "verbal noun", "independent noun",
                                          "こそあど word", "オノマトペ"])
        beyond = {}
        s = wanikani_api.subject(9, r, beyond_the_fork=beyond)
        self.assertEqual(s.parts_of_speech, ("noun", "verbal_noun", "independent_noun",
                                             "こそあど_word", "オノマトペ"))
        self.assertEqual(beyond, {"verbal_noun": [9], "independent_noun": [9],
                                  "こそあど_word": [9], "オノマトペ": [9]})
        from terrain import relations as rel
        _, notes = rel.derive([s])
        self.assertEqual(notes.as_dict()["part_of_speech_the_fork_does_not_know"]["count"], 4)

    def test_a_reading_of_an_unknown_type_is_dropped_and_no_type_stays_untyped(self):
        kanji = Subject(id=8, type="kanji", level=1, characters="例",
                        readings=(Reading("れい", True, "onyomi"),),
                        meanings=(Meaning("Example", "primary"),))
        r = record(kanji)
        r["data"]["readings"] += [{"reading": "たとえ", "primary": False, "type": "mystery"},
                                  {"reading": "ためし", "primary": False}]
        s = wanikani_api.subject(8, r)
        self.assertEqual(s.readings, (Reading("れい", True, "onyomi"),
                                      Reading("ためし", False, None)))

    def test_a_word_left_with_no_reading_is_kana_vocabulary(self):
        word = Subject(id=7, type="vocabulary", level=1, characters="ええ",
                       meanings=(Meaning("Yes", "primary"),))
        self.assertEqual(wanikani_api.subject(7, record(word)).type, "kana_vocabulary")

    def test_accepted_answer_is_not_read_as_the_fork_does_not_read_it(self):
        kanji = Subject(id=6, type="kanji", level=1, characters="例",
                        meanings=(Meaning("Example", "primary"), Meaning("Case", "secondary")))
        r = record(kanji)
        r["data"]["meanings"][1]["accepted_answer"] = False
        self.assertEqual(wanikani_api.subject(6, r).meanings[1], Meaning("Case", "secondary"))


class Fetching(Workspace):
    def server(self, subjects=None, **options):
        subjects = subjects if subjects is not None else fixture_subjects.core()
        return FakeWaniKani([record(s, updated_at=W1) for s in subjects], **options)

    def test_a_first_fetch_pages_through_every_subject(self):
        server = self.server()
        result = self.fetch(server)
        cached = wanikani_api.load(self.dir)
        self.assertEqual(cached.read.subjects, fixture_subjects.core())
        self.assertTrue(result["full"])
        self.assertEqual(result["updated_after"], W1)
        self.assertEqual(cached.read.updated_after, W1)
        self.assertEqual(cached.read.levels_granted, 60)
        pages = -(-len(fixture_subjects.core()) // server.per_page)
        self.assertEqual(result["requests"], 1 + pages)

    def test_the_cache_keeps_no_prose_and_no_token(self):
        self.fetch(self.server())
        written = self.every_written_byte()
        self.assertTrue(written)
        self.assertNotIn(fixture_api.PROSE_CANARY.encode(), written)
        self.assertNotIn(TOKEN.encode(), written)
        self.assertNotIn(TOKEN, "\n".join(self.logged))
        kept = json.loads((self.dir / "subjects.json").read_text())["subjects"]
        for r in kept.values():
            self.assertLessEqual(set(r["data"]), set(wanikani_api.KEPT))

    def test_the_cache_is_private(self):
        self.fetch(self.server())
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        for path in self.dir.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)

    def test_a_refresh_with_nothing_new_is_two_conditional_requests(self):
        server = self.server()
        self.fetch(server)
        server.requests.clear()
        result = self.fetch(server)
        self.assertEqual(result["requests"], 2)
        self.assertEqual(result["changed"], 0)
        user, subjects = server.requests
        self.assertIn("If-None-Match", user[1])
        self.assertIn(f"updated_after={W1.replace(':', '%3A')}", subjects[0])
        # The first time a watermark's URL is asked it has no validators; the next time it does.
        server.requests.clear()
        self.fetch(server)
        self.assertIn("If-None-Match", server.requests[1][1])
        self.assertIn("If-Modified-Since", server.requests[1][1])

    def test_an_edit_is_fetched_and_moves_the_watermark(self):
        server = self.server()
        self.fetch(server)
        kanji = next(s for s in fixture_subjects.core() if s.characters == "上"
                     and s.type == "kanji")
        edited = dataclasses.replace(kanji, meanings=kanji.meanings + (Meaning("Upward",
                                                                                "secondary"),))
        server.edit(record(edited, updated_at=W2))
        result = self.fetch(server)
        self.assertFalse(result["full"])
        self.assertEqual((result["changed"], result["updated_after"]), (1, W2))
        read = wanikani_api.read(self.dir)
        self.assertIn(Meaning("Upward", "secondary"),
                      next(s for s in read.subjects if s.id == kanji.id).meanings)

    def test_a_hidden_subject_is_kept_out_of_the_build(self):
        server = self.server()
        self.fetch(server)
        hidden = fixture_subjects.core()[0]
        server.edit(record(hidden, updated_at=W2, hidden_at=W2))
        self.fetch(server)
        cached = wanikani_api.load(self.dir)
        self.assertEqual(cached.hidden, {hidden.id: W2})
        self.assertNotIn(hidden.id, {s.id for s in cached.read.subjects})

    def test_a_429_is_waited_out_until_the_reset(self):
        server = self.server()
        server.rate_limited = 1
        self.fetch(server)
        self.assertEqual(self.slept[0], 31)
        self.assertTrue(any("429" in line for line in self.logged))

    def test_a_refused_token_stops_it(self):
        with self.assertRaises(wanikani_api.TokenError):
            wanikani_api.fetch(wanikani_api.Token("wrong"), self.dir, send=self.server(),
                               log=self.logged.append)

    def test_the_token_goes_to_wanikani_and_nowhere_else(self):
        server = self.server()
        server.next_url_host = "elsewhere.example"
        with self.assertRaisesRegex(wanikani_api.APIError, "elsewhere.example"):
            self.fetch(server)
        hosts = {url.split("/")[2] for url, _ in server.requests}
        self.assertEqual(hosts, {wanikani_api.HOST})
        for bad in ("http://api.wanikani.com/v2/user", "https://api.wanikani.com.evil/v2/user",
                    "https://user@api.wanikani.com/v2/user", "https://api.wanikani.com/v1/x",
                    "https://api.wanikani.com:8443/v2/user"):
            with self.assertRaises(wanikani_api.APIError, msg=bad):
                wanikani_api.check_url(bad)

    def test_a_redirect_is_refused_rather_than_followed(self):
        handler = wanikani_api._NoRedirect()
        with self.assertRaises(wanikani_api.APIError):
            handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example/")


class TheSubscription(Workspace):
    """Only subjects at or below the account's line are fetched, kept, or built (T5.2)."""

    def server(self, subscription):
        return FakeWaniKani([record(s, updated_at=W1) for s in fixture_subjects.everything()],
                            subscription=subscription)

    def test_a_free_account_asks_for_and_gets_levels_one_to_three(self):
        server = self.server({"active": False, "type": "free", "max_level_granted": 3})
        self.fetch(server)
        self.assertTrue(all("levels=1%2C2%2C3" in url for url, _ in server.requests[1:]))
        read = wanikani_api.read(self.dir)
        self.assertEqual(read.levels_granted, 3)
        self.assertTrue(read.subjects)
        self.assertLessEqual(max(s.level for s in read.subjects), 3)
        kept = json.loads((self.dir / "subjects.json").read_text())["subjects"]
        self.assertLessEqual(max(r["data"]["level"] for r in kept.values()), 3)

    def test_an_unknown_subscription_is_free(self):
        self.assertEqual(wanikani_api.levels_granted({"type": "unknown",
                                                      "max_level_granted": 60}), 3)
        self.assertEqual(wanikani_api.levels_granted(None), 3)
        self.assertEqual(wanikani_api.levels_granted({"type": "lifetime",
                                                      "max_level_granted": 60}), 60)

    def test_a_refund_is_seen_on_the_next_refresh_and_the_rest_is_dropped(self):
        server = self.server({"active": True, "type": "lifetime", "max_level_granted": 60})
        self.fetch(server)
        self.assertGreater(max(s.level for s in wanikani_api.read(self.dir).subjects), 3)
        server.subscription = {"active": False, "type": "free", "max_level_granted": 3}
        result = self.fetch(server)
        self.assertTrue(result["full"])
        kept = json.loads((self.dir / "subjects.json").read_text())["subjects"]
        self.assertLessEqual(max(r["data"]["level"] for r in kept.values()), 3)

    def test_a_free_build_holds_no_relation_above_the_line(self):
        server = self.server({"active": False, "type": "free", "max_level_granted": 3})
        self.fetch(server)
        path, manifest = build.build(out_dir=self.root / "dist", api=self.dir,
                                     inputs=fixture_sources.inputs())
        from terrain import store
        db = store.open_readonly(path)
        try:
            self.assertEqual(db.execute("SELECT max(level) FROM subject").fetchone()[0], 3)
            self.assertEqual(db.execute(
                "SELECT count(*) FROM relation WHERE a NOT IN (SELECT id FROM subject) "
                "OR b NOT IN (SELECT id FROM subject)").fetchone()[0], 0)
            self.assertEqual(dict(db.execute("SELECT key, value FROM meta WHERE key LIKE "
                                             "'wanikani_%'")),
                             {"wanikani_levels_granted": "3", "wanikani_updated_after": W1})
        finally:
            db.close()


class Tokens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "token"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text, mode):
        self.file.write_text(text)
        os.chmod(self.file, mode)

    def test_from_the_environment_or_a_private_file(self):
        self.assertEqual(wanikani_api.load_token(environ={"WANIKANI_API_TOKEN": TOKEN}).header(),
                         f"Bearer {TOKEN}")
        self.write(TOKEN + "\n", 0o600)
        self.assertEqual(wanikani_api.load_token(self.file, environ={}).header(),
                         f"Bearer {TOKEN}")
        self.assertEqual(wanikani_api.load_token(
            environ={"WANIKANI_API_TOKEN_FILE": str(self.file)}).header(), f"Bearer {TOKEN}")

    def test_a_file_others_can_read_is_refused_and_the_error_holds_no_token(self):
        self.write(TOKEN, 0o644)
        with self.assertRaises(wanikani_api.TokenError) as caught:
            wanikani_api.load_token(self.file, environ={})
        self.assertIn("chmod 600", str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_no_token_or_a_malformed_one_is_refused_without_echoing_it(self):
        with self.assertRaises(wanikani_api.TokenError):
            wanikani_api.load_token(environ={})
        with self.assertRaises(wanikani_api.TokenError) as caught:
            wanikani_api.load_token(environ={"WANIKANI_API_TOKEN": TOKEN + " oops"})
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_the_token_never_prints(self):
        t = wanikani_api.Token(TOKEN)
        self.assertNotIn(TOKEN, repr(t) + str(t) + f"{t}" + repr([t]) + repr({"t": t}))


VERBAL_NOUNS = {22460, 22610, 22810}  # 発表, 除外, 疎外: the fixture's words the fork drops a part of


def as_the_fork(subjects):
    return [dataclasses.replace(s, parts_of_speech=tuple(
        p for p in s.parts_of_speech if p in wanikani.FORK_PARTS_OF_SPEECH)) for s in subjects]


class TheBuild(Workspace):
    """The version is the subjects as read, whichever input they came from (T5.4); and since
    T5.1 the API's subjects hold what the fork drops, so the two inputs differ by exactly that."""

    def builds(self, api_subjects, cache_subjects):
        self.fetch(FakeWaniKani([record(s, updated_at=W1) for s in api_subjects]))
        cache = make_cache(self.root / "cache.db", cache_subjects, updated_after=W1)
        inputs = fixture_sources.inputs()
        by_cache, _ = build.build(cache, self.root / "from-cache", inputs=inputs)
        by_api, manifest = build.build(out_dir=self.root / "from-api", inputs=inputs,
                                       api=self.dir)
        return by_cache, by_api, manifest

    def test_same_subjects_same_version_and_the_watermark_beside_it(self):
        subjects = as_the_fork(fixture_subjects.everything())
        by_cache, by_api, manifest = self.builds(subjects, subjects)
        self.assertEqual(by_cache.name, by_api.name)
        from terrain import store
        cache_lines, api_lines = (set(store.dump(p).splitlines()) for p in (by_cache, by_api))
        # Only the input's name differs, and the API adds the account's levels, which the cache
        # does not say. The watermark is the same, from the cache's sync table.
        only_cache, only_api = cache_lines - api_lines, api_lines - cache_lines
        self.assertEqual(len(only_cache), 1, only_cache)
        self.assertIn("from the tsurukame cache", only_cache.pop())
        self.assertEqual(len(only_api), 2, only_api)
        self.assertTrue(any("from WaniKani's API" in line for line in only_api))
        self.assertTrue(any("wanikani_levels_granted" in line for line in only_api))
        self.assertTrue(any("wanikani_updated_after" in line and W1 in line
                            for line in cache_lines & api_lines))
        wk = next(s for s in manifest["sources"] if s["key"] == "wanikani")
        self.assertEqual((wk["input"], wk["levels_granted"], wk["updated_after"]),
                         ("api", 60, W1))
        self.assertNotIn(TOKEN.encode(), self.every_written_byte())

    def test_the_api_keeps_the_parts_of_speech_the_fork_drops(self):
        subjects = fixture_subjects.everything()
        by_cache, by_api, manifest = self.builds(subjects, subjects)
        self.assertNotEqual(by_cache.name, by_api.name)
        from terrain import store
        rows = {}
        for name, path in (("cache", by_cache), ("api", by_api)):
            db = store.open_readonly(path)
            try:
                rows[name] = {sid for (sid,) in db.execute(
                    "SELECT subject FROM part_of_speech WHERE part_of_speech = 'verbal_noun'")}
            finally:
                db.close()
        self.assertEqual(rows, {"cache": set(), "api": VERBAL_NOUNS})
        self.assertEqual(manifest["notes"]["part_of_speech_the_fork_does_not_know"]["count"], 3)

    def test_the_comparison_explains_each_difference(self):
        subjects = fixture_subjects.everything()
        server = FakeWaniKani([record(s, updated_at=W1) for s in subjects])
        edited, gone, quietly = subjects[0], subjects[1], subjects[2]
        server.edit(record(dataclasses.replace(edited, level=edited.level + 1),
                           updated_at=W2))
        server.edit(record(gone, updated_at=W2, hidden_at=W2))
        server.edit(record(dataclasses.replace(quietly, level=quietly.level + 1),
                           updated_at=W1))  # changed, yet dated before the cache: unexplained
        new = Subject(id=99999, type="kanji", level=5, characters="新",
                      meanings=(Meaning("New", "primary"),))
        server.edit(record(new, updated_at=W2))
        self.fetch(server)
        cache = wanikani.read_cache(make_cache(self.root / "cache.db", subjects,
                                               updated_after=W1))
        found = compare.compare(cache, wanikani_api.load(self.dir))
        self.assertEqual({k: [sid for sid, _ in v] for k, v in found.items()},
                         {"edited_since_the_cache": [edited.id], "hidden_by_wanikani": [gone.id],
                          "unexplained": [quietly.id], "new_since_the_cache": [new.id],
                          "parts_of_speech_the_fork_drops": sorted(VERBAL_NOUNS)})
        self.assertEqual({tuple(d["kept"]) for _, d in found["parts_of_speech_the_fork_drops"]},
                         {("verbal_noun",)})
        self.assertEqual(found["edited_since_the_cache"][0][1]["differs"],
                         {"level": [edited.level, edited.level + 1]})


if __name__ == "__main__":
    unittest.main()
