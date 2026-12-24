"""Made files: pinned apart from the public datasets, and fetched back from a release that holds one."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from terrain import sources

CONTENT = b"an atlas, made here"
DIGEST = hashlib.sha256(CONTENT).hexdigest()


def lock_with(entry):
    return {"sources": {"atlas": {"file": "atlas-test.sqlite", "kind": "made", "version": "test",
                                  "made_by": "python -m atlas cut", "sha256": DIGEST, **entry}}}


class MadeFiles(unittest.TestCase):
    BACKED_UP = {"release": "terrain-v1-test", "repository": "someone/private"}

    def fetch(self, entry, download=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            lock = tmp / "lock.json"
            lock.write_text(json.dumps(lock_with(entry)))
            logged = []
            with mock.patch.object(sources.subprocess, "run", side_effect=download) as run:
                sources.fetch(lock_path=lock, directory=tmp / "sources", log=logged.append)
            return run, logged

    def test_a_made_file_without_a_release_is_only_reported(self):
        run, logged = self.fetch({})
        run.assert_not_called()
        self.assertIn("It is made, not downloaded", logged[0])

    def test_a_made_file_with_a_release_is_downloaded_from_it_and_checked(self):
        def download(argv, check):
            Path(argv[argv.index("--dir") + 1], "atlas-test.sqlite").write_bytes(CONTENT)
        run, logged = self.fetch(self.BACKED_UP, download)
        argv = run.call_args.args[0]
        self.assertEqual(argv[:4], ["gh", "release", "download", "terrain-v1-test"])
        self.assertIn("someone/private", argv)
        self.assertEqual(logged[-1], "atlas: test ok")

    def test_a_downloaded_file_must_match_its_hash(self):
        def download(argv, check):
            Path(argv[argv.index("--dir") + 1], "atlas-test.sqlite").write_bytes(b"something else")
        with self.assertRaises(sources.SourceError):
            self.fetch(self.BACKED_UP, download)

    def test_a_release_with_no_repository_is_refused(self):
        with self.assertRaises(sources.SourceError):
            self.fetch({"release": "terrain-v1-test"})


class TwoLocks(unittest.TestCase):
    PUBLIC = {"file": "words.json", "url": "https://example.com/words.json", "sha256": DIGEST}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lock = Path(tmp.name) / "sources.lock.json"
        self.made = self.lock.with_name(sources.MADE)
        self.lock.write_text(json.dumps({"about": "x", "sources": {"words": self.PUBLIC}}))

    def test_a_new_checkout_has_only_the_public_datasets(self):
        self.assertEqual(set(sources.load_lock(self.lock)["sources"]), {"words"})
        sources.save_lock(sources.load_lock(self.lock), self.lock)
        self.assertFalse(self.made.exists())

    def test_a_made_file_is_pinned_in_the_other_lock(self):
        lock = sources.load_lock(self.lock)
        lock["sources"]["atlas"] = lock_with({})["sources"]["atlas"]
        sources.save_lock(lock, self.lock)
        self.assertEqual(set(json.loads(self.lock.read_text())["sources"]), {"words"})
        self.assertEqual(set(json.loads(self.made.read_text())["sources"]), {"atlas"})
        self.assertEqual(sources.load_lock(self.lock), lock)

    def test_the_made_lock_may_be_a_link_to_a_file_kept_elsewhere(self):
        elsewhere = self.lock.with_name("kept.json")
        elsewhere.write_text(json.dumps({"sources": {}}))
        self.made.symlink_to(elsewhere)
        lock = sources.load_lock(self.lock)
        lock["sources"].update(lock_with({})["sources"])
        sources.save_lock(lock, self.lock)
        self.assertTrue(self.made.is_symlink())
        self.assertIn("atlas", json.loads(elsewhere.read_text())["sources"])

    def test_the_repository_pins_nothing_made_here(self):
        committed = json.loads(sources.LOCK.read_text(encoding="utf-8"))["sources"]
        self.assertEqual([k for k, e in committed.items() if e.get("made_by")], [])


if __name__ == "__main__":
    unittest.main()
