"""BRIEF.md §9.7: no WaniKani prose, no token and no downloaded dataset in the repository."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from terrain import checks
from tests.support import REAL_CACHE


def run(**kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = checks.check_repository(**kwargs)
    return code, out.getvalue()


class Repository(unittest.TestCase):
    def test_nothing_in_the_repository(self):
        code, report = run(cache_path=REAL_CACHE if REAL_CACHE.is_file() else None)
        self.assertEqual(code, 0, report)

    def test_a_planted_token_and_dataset_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Assembled here, so that this file itself holds nothing UUID-shaped.
            uuid = "-".join(["01234567", "89ab", "cdef", "0123", "456789abcdef"])
            (root / "notes.md").write_text(f"id {uuid}\n")
            (root / "JMdict_e.xml").write_text("<JMdict/>\n")
            code, report = run(root=root)
        self.assertEqual(code, 1)
        self.assertIn("notes.md:1: a UUID-shaped string", report)
        self.assertIn("JMdict_e.xml: named like a public dataset", report)
        self.assertNotIn("456789abcdef", report, "the finding must not print the token")

    @unittest.skipUnless(REAL_CACHE.is_file(), f"no cache at {REAL_CACHE}")
    def test_planted_prose_is_found_without_being_printed(self):
        # The positive control for the prose comparison: a piece of a real explanation and of a
        # real context sentence, written to a temporary directory outside the repository.
        db = checks._open_cache(REAL_CACHE)
        english = japanese = None
        try:
            for _, pb in db.execute("SELECT id, pb FROM subjects WHERE type = 3 ORDER BY id"):
                for field, text, is_japanese in checks._prose(pb):
                    if is_japanese and japanese is None and len(text) >= 14:
                        japanese = text[2:14]
                    elif not is_japanese and english is None and len(text) >= 120:
                        english = text[30:110]
                if english and japanese:
                    break
        finally:
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text(f"before\n{english}\nafter\n", encoding="utf-8")
            (root / "b.py").write_text(f'x = "{japanese}"\n', encoding="utf-8")
            code, report = run(cache_path=REAL_CACHE, root=root)
        self.assertEqual(code, 1)
        self.assertIn("a.md: shares 32 characters", report)
        self.assertIn("b.py: shares 10 characters with the context sentence", report)
        self.assertNotIn(english[:20], report)
        self.assertNotIn(japanese, report)


if __name__ == "__main__":
    unittest.main()
