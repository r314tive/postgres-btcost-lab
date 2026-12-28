"""Run with python -B -m unittest -v test_paired from this directory. No database."""
import contextlib
import io
import json
from fractions import Fraction as F
import unittest
from unittest.mock import patch

import paired as p


def plan(b, path="U"):
    root = {"Actual Rows": 1.0, "Actual Loops": 1, "Shared Hit Blocks": b}
    name = "acct_u" if path.endswith("U") else "acct_ver"
    if path == "S":
        root["Node Type"] = "Seq Scan"
    elif path[0] == "B":
        root["Node Type"] = "Bitmap Heap Scan"
        root["Plans"] = [{"Node Type": "Bitmap Index Scan", "Index Name": name, "Shared Hit Blocks": 91}]
    else:
        root.update({"Node Type": "Index Scan", "Index Name": name})
    return {"Plan": root}


def row(case=p.CASES[0], arm=p.PA, build="project", rep=0, cold=10, hot=10):
    return {"case": case, "arm": arm, "build": build, "rep": rep,
            "plans": {q: plan(hot if q.startswith("hot") else cold,
                              "V" if q.endswith("_ver") else "U") for q in p.QUERIES}}


def complete(reps=1):
    return [row(c, a, v, r) for c in p.CASES for a in p.ARMS for v in p.BUILDS for r in range(reps)]


class PairedTest(unittest.TestCase):
    def test_buffers_root_only(self):
        doc = plan(4, "BU")
        doc["Plan"].update({"Shared Read Blocks": 2, "Local Hit Blocks": 3,
                            "Local Read Blocks": 7, "Temp Read Blocks": 500})
        self.assertEqual(p.measure([doc]), (16, "BU"))

    def test_reject_broken_plans(self):
        for key, x in [("Actual Rows", 0), ("Actual Loops", 2), ("Actual Rows", True),
                       ("Shared Hit Blocks", -1), ("Shared Hit Blocks", 1.5)]:
            obj = row()
            obj["plans"]["cold"]["Plan"][key] = x
            with self.subTest(key=key, bad=x), self.assertRaises(ValueError):
                p.analyze([obj])

    def test_reject_invalid_inputs(self):
        obj = row()
        obj["plans"].pop("hot_force_u")
        for bad in ([], [row(), row()], [obj], [row(rep=-1)], [row(arm="arbitrary")]):
            with self.assertRaises(ValueError):
                p.analyze(bad)
        with patch.object(p.Path, "open", return_value=io.StringIO('{"rep":0,"rep":1}\n')):
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                list(p.read_jsonl("bad.jsonl"))

    def test_invalid_forced_path_does_not_invalidate_native(self):
        obj = row(cold=14, hot=11)
        obj["plans"]["cold_force_u"] = plan(13, "BV")
        z = p.analyze([obj, row(build="v2")])
        self.assertEqual(len(z["forced"]), 1)
        self.assertEqual(z["samples"][p.CASES[0], p.PA, "U-V:project"], {})
        self.assertEqual(z["samples"][p.CASES[0], p.PA, "project-v2"], {0: (4, 1)})

    def test_pairing_not_by_position_or_unmatched_means(self):
        a = [row(rep=2, cold=100), row(rep=0, cold=14), row(build="v2", rep=0, cold=21),
             row(build="v2", rep=1, cold=3)]
        key = (p.CASES[0], p.PA, "project-v2")
        z = p.analyze(a)
        self.assertEqual(z["samples"][key], {0: (-7, 0)})
        self.assertTrue(z["unstable"])
        self.assertEqual(p.render(z), p.render(p.analyze(reversed(a))))

    def test_factorial_signs_and_missing_quartets(self):
        c = p.CASES[1]
        rows = [row(c, a, v, r, cold=5+d if v == "project" else 5)
                for a, d in zip(p.ARMS, (1, 4, 3, 10)) for r in (0, 1)
                for v in ("project", "v2") if (a, v, r) != (p.PV, "v2", 1)]
        z = p.analyze(rows)
        self.assertEqual(z["effects"][c, "project-v2"],
                         {0: ((2, 0), (6, 0), (3, 0), (7, 0), (4, 0))})
        self.assertEqual(set(z["effects"][c, "project"]), {0, 1})
        self.assertEqual(set(z["effects"][c, "U-V:project"]), {0, 1})

    def test_controls_and_references(self):
        self.assertEqual(p.reference(p.GUARD, "base", "hot"), (5, "BV"))
        self.assertEqual(p.reference(p.GUARD, "v2", "hot"), (304, "BU"))
        self.assertEqual(p.reference(p.CASES[0], "project", "cold"), (9, "S"))
        obj = row(p.GUARD, p.RA, "v2")
        obj["plans"]["hot"] = plan(304, "U")
        z = p.analyze([obj])
        self.assertTrue(any(q == "hot" for k, q, src, got in z["original"]))
        alt = row(build="v2")
        alt["plans"]["cold_force_u"] = plan(10, "BU")
        self.assertEqual(len(p.analyze([row(), alt])["drift"]), 1)

    def test_mixtures(self):
        self.assertEqual(p.crossing((1, -299)), F(1, 300))
        self.assertEqual(p.crossing((F(12, 5), F(-293, 5))), F(12, 305))
        self.assertIsNone(p.crossing((3, 1)))
        self.assertIsNone(p.crossing((0, 0)))
        self.assertEqual(p._threshold((-3, 0)), "p < 1")
        self.assertEqual(p._threshold((0, -4)), "p > 0")
        self.assertEqual(p._threshold((-3, 1)), "p < 3/4")

    def test_full_and_sparse(self):
        data = complete(2)
        z = p.analyze(data)
        self.assertEqual(len(z["data"]), 160)
        self.assertEqual(z["repeated"], 80)
        for key in ("missing", "unstable", "drift", "forced"):
            self.assertFalse(z[key])
        self.assertIn("t002854", p.render(z))
        self.assertEqual(len(p.analyze([row()])["missing"]), 79)
        self.assertTrue(p.render(p.analyze([row(build="tail")])))

    def test_released_gate_and_one_large_trade(self):
        rows = complete()
        for item in rows:
            if item["arm"] != p.RA:
                continue
            c, v = item["case"], item["build"]
            item["plans"] = {q: plan(*p.reference(c, v, q)) for q in p.QUERIES}
        z = p.analyze(rows)
        self.assertFalse(z["original"])
        self.assertEqual(len(p.gate(z, "base")["fixed"]), 4)
        self.assertTrue(p.gate(z, "tail")["passed"])
        self.assertEqual(p.gate(z, "v2")["worse"], 1)
        self.assertFalse(p.gate(z, "v2")["kept"])
        self.assertIsNone(p.gate(p.analyze(rows[:-1]), "base"))
        self.assertIn("p > 12/305", p.render(z))

    def test_cli_writes_markdown_only(self):
        line = json.dumps(row()) + "\n"
        with patch.object(p.Path, "open", return_value=io.StringIO(line)), \
             patch.object(p.Path, "write_bytes") as save:
            p.main(["a.jsonl", "--out", "a.md"])
            self.assertIn("PostgreSQL", save.call_args.args[0].decode("utf-8"))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            p.main(["a.jsonl", "--out", "a.jsonl"])


if __name__ == "__main__":
    unittest.main()
