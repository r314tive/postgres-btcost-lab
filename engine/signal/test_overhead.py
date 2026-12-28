"""Run with python -B -m unittest test_overhead."""

import unittest
from math import comb, inf, nan

from overhead import summarize


class OverheadTests(unittest.TestCase):
    def test_paired_statistics_not_marginal_differences(self):
        values = [(5.0, 10.0), (10.0, 9.0), (100.0, 70.0)]
        result = summarize(values)
        self.assertEqual(result["pairs"], 3)
        self.assertEqual(result["before_us"], 10.0)
        self.assertEqual(result["after_us"], 10.0)
        self.assertEqual(result["delta_us"], -1.0)
        self.assertAlmostEqual(result["change_pct"], -10.0)
        self.assertEqual((result["faster"], result["equal"], result["slower"]), (2, 0, 1))
        self.assertEqual(summarize(values[::-1]), result)

    def test_even_sample_and_ties(self):
        r = summarize([(10.0, 0.0), (4.0, 4.0), (4.0, 6.0), (5.0, 10.0)])
        self.assertEqual((r["before_us"], r["after_us"]), (4.5, 5.0))
        self.assertEqual((r["delta_us"], r["change_pct"]), (1.0, 25.0))
        self.assertEqual((r["faster"], r["equal"], r["slower"]), (1, 1, 2))
        r = summarize([(3.0, 3.0)] * 8)
        self.assertEqual(r["delta_ci95_us"], [0.0, 0.0])
        self.assertEqual(r["equal"], 8)

    def test_small_sample(self):
        for n in range(1, 6):
            r = summarize([(1.0, 1.5)] * n)
            self.assertIsNone(r["delta_ci95_us"])
            self.assertIsNone(r["ci95_coverage"])
        r = summarize([(4.0, float(x)) for x in range(6)])
        self.assertEqual(r["delta_ci95_us"], [-4.0, 1.0])
        self.assertEqual(r["ci95_coverage"], 62 / 64)

    def test_exact_central_ranks(self):
        # Reconstruct the included sign counts independently with math.comb.
        for n in range(6, 81):
            with self.subTest(n=n):
                r = summarize([(1.0, float(i + 1)) for i in reversed(range(1, n + 1))])
                lo, hi = map(int, r["delta_ci95_us"])
                self.assertEqual(hi, n + 1 - lo)
                covered = sum(comb(n, i) for i in range(lo, n + 1 - lo))
                self.assertGreaterEqual(20 * covered, 19 * 2**n)
                self.assertLess(20 * (covered - 2 * comb(n, lo)), 19 * 2**n)
                self.assertEqual(r["ci95_coverage"], covered / 2**n)

    def test_invalid_times(self):
        for values in ([], [(0, 4)], [(-1, 1)], [(1, -2)], [(inf, 1)], [(1, nan)]):
            with self.assertRaises(ValueError):
                summarize(values)


if __name__ == "__main__":
    unittest.main()
