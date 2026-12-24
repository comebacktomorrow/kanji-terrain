"""What neural/vectors.py writes is what terrain/embeddings.py reads.

The writer needs numpy (the neural tool's environment); where numpy is missing this is skipped,
and tests/fixture_embeddings.py's stdlib writer stands in for it in the build's tests.
"""

import random
import struct
import tempfile
import unittest
from pathlib import Path

from terrain import embeddings
from terrain.text import MEANING_RULE

try:
    import numpy as np

    from neural import vectors
except ImportError:  # the build's own environment: standard library only
    np = None


@unittest.skipIf(np is None, "numpy is not installed here (neural/requirements.txt)")
class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(20260925)
        cls.texts = sorted({"".join(random.Random(i).choices("abcdefgh", k=5))
                            for i in range(300)})
        matrix = rng.normal(size=(len(cls.texts), 8)).astype(np.float32)
        matrix[5] = matrix[4]  # two strings with the same vector: a tie
        cls.matrix = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = vectors.write(Path(cls.tmp.name) / "v.sqlite", "test", {"model": "test"},
                                 cls.texts, cls.matrix, {"q": [1]}, MEANING_RULE)
        cls.loaded = embeddings.load(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_vectors_come_back_as_written(self):
        self.assertEqual(self.loaded.key, "test")
        self.assertEqual(self.loaded.recipe, {"model": "test"})
        self.assertEqual(self.loaded.calibration, {"q": [1]})
        for i, t in enumerate(self.texts):
            self.assertEqual(self.loaded.vectors[t], self.matrix[i].astype("<f4").tobytes())
            self.assertEqual(struct.unpack("<8f", self.loaded.vectors[t]),
                             tuple(float(x) for x in self.matrix[i]))

    def test_each_list_is_the_nearest_first_and_ties_go_by_id(self):
        for i, t in enumerate(self.texts):
            listed = self.loaded.neighbours[t]
            self.assertEqual(len(listed), vectors.NEIGHBOURS)
            self.assertNotIn(t, [o for o, _ in listed])
            keys = [(-c, self.texts.index(o)) for o, c in listed]
            self.assertEqual(keys, sorted(keys))
            exact = sorted(((-float(np.float64(self.matrix[i]) @ np.float64(self.matrix[j])), j)
                            for j in range(len(self.texts)) if j != i))[:vectors.NEIGHBOURS]
            self.assertEqual([self.texts[j] for _, j in exact], [o for o, _ in listed])
        self.assertEqual(self.loaded.neighbours[self.texts[4]][0][0], self.texts[5])

    def test_both_lists_give_a_pair_the_same_cosine(self):
        cos = {}
        for t, listed in self.loaded.neighbours.items():
            for o, c in listed:
                key = (min(t, o), max(t, o))
                self.assertEqual(cos.setdefault(key, c), c, key)


if __name__ == "__main__":
    unittest.main()
