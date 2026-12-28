"""Run in this directory with python -B -m unittest test_seen_design.

Optionally set MATRIX_ROOT to the directory containing matrix.py and mix.py.
"""
import os
from pathlib import Path
import re
import sys
import unittest

from seen_design import transform


def inputs():
    default = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(os.environ.get("MATRIX_ROOT", default)))
    try:
        from matrix import build
        return build()
    finally:
        sys.path.pop(0)


class TestPrior(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = inputs()

    def test_cells(self):
        self.assertEqual(len(self.cells), 20)
        distinct = set()
        for name, body in self.cells.items():
            first = body.index(b"PREPARE bt_probe(")
            for hot, number in ((True, 7), (False, 8)):
                with self.subTest(name=name, hot=hot):
                    out = transform(body, hot)
                    distinct.add(out)
                    before, after = out.split(b"PREPARE bt_probe(", 1)
                    self.assertEqual(before[:first], body[:first])
                    self.assertTrue(before[:first].endswith(b"BEGIN;\n"))
                    prior = before[first:]
                    self.assertEqual(prior.count(b"EXPLAIN ("), 1)
                    self.assertIn(b"\\echo OBS prior\nEXPLAIN (ANALYZE, BUFFERS, "
                                  b"TIMING OFF, FORMAT JSON)\nSELECT * FROM acct "
                                  b"WHERE code = 'account-code-with-long-name-%040d';\n"
                                  % number, prior)
                    for k, flag in ((b"seqscan", b"off"), (b"bitmapscan", b"off"),
                                    (b"indexscan", b"on"), (b"indexonlyscan", b"off")):
                        self.assertIn(b"SET LOCAL enable_" + k + b" = " + flag + b";",
                                      prior.split(b"\\echo OBS")[0])
                        self.assertIn(b"SET LOCAL enable_" + k + b" = :'seen_saved_",
                                      prior.split(b"\\echo OBS")[1])
                    self.assertEqual(b"PREPARE bt_probe(" + after,
                                     body[first:].replace(b"\\g /dev/null\n", b""))
                    self.assertNotIn(b"/dev/null", out)
                    self.assertEqual(out.count(b"EXPLAIN (ANALYZE"), 7)
                    self.assertEqual(re.findall(rb"^\\echo (.*)$", out, re.M),
                                     [b"OBS prior", b"CASE hot", b"CASE cold",
                                      b"CASE hot_force_u", b"CASE cold_force_u",
                                      b"CASE hot_force_ver", b"CASE cold_force_ver"])
                    self.assertEqual(out.count(b"\n\\g\n"), 6)
        self.assertEqual(len(distinct), 40)

    def test_bad_input(self):
        body = next(iter(self.cells.values()))
        with self.assertRaises(ValueError):
            transform(transform(body, True), False)
        with self.assertRaises(ValueError):
            transform(body.replace(b"\\g /dev/null\n", b"", 1), True)
        with self.assertRaises(TypeError):
            transform(body, 1)


if __name__ == "__main__":
    unittest.main()
