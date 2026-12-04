import math
import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "epump"))
from analysis import calculate  # noqa: E402


class AnalysisTests(unittest.TestCase):
    def test_parallel_and_opposite(self):
        self.assertEqual(calculate([0, -1, 1], [0, -2, 2]), (1.0, 2.0))
        self.assertEqual(calculate([0, -1, 1], [0, 2, -2]), (-1.0, -2.0))

    def test_orthogonal(self):
        cosine, l2 = calculate([0, -1, 1, 0, 0], [0, 0, 0, -1, 1])
        self.assertEqual((cosine, l2), (0.0, 0.0))

    def test_zero_norms(self):
        self.assertEqual(calculate([0, 0, 0], [0, -1, 1]), (None, None))
        self.assertEqual(calculate([0, -1, 1], [0, 0, 0]), (None, 0.0))

    def test_invalid_members(self):
        for a, b in [([0, 1], [0, 1]), ([0, 1, 2], [0, 1, 2, 3, 4]), ([0, math.nan, 2], [0, 1, 2])]:
            with self.assertRaises(ValueError):
                calculate(a, b)


if __name__ == '__main__':
    unittest.main()
