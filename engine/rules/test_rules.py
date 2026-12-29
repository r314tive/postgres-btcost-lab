from pathlib import Path
from fractions import Fraction as F
from itertools import product
from tempfile import TemporaryDirectory
import copy
import io
import json
import tarfile
import unittest

import inputs  # Set up the paths for the original client checks.
import allocperf
import measure
import mixcheck
import records
from bounds import SCALE


class MathTest(unittest.TestCase):
    def setUp(self):
        # The second member of a pair is always 40 µs slower.
        self.data = {(case, build, i): (70, 100 + 10*(i//2) + 40*(i%2) - j*2)
                     for case, build, i in product(["x", "y"], measure.BUILDS, range(6))
                     for j in [measure.BUILDS.index(build)]}

    def test_recorded_addition(self):
        # The two half-ulp increments round away separately.
        self.assertEqual(measure.ordered_sum([1., 2.**-53, 2.**-53]), 1.)

    def test_paired_samples(self):
        samples = measure.draws(2, 3, 80)
        choices = list(product(range(3), repeat=3))
        for index, totals in zip(samples, measure.resample(self.data, ["x", "y"], 3, samples)):
            # Middle two are the largest forward time and the smallest reversed time.
            expected = sum(120 + 5*(max(choices[j]) + min(choices[j])) for j in index)
            self.assertEqual(totals[0] - totals[1], 4)
            self.assertEqual(totals[0], expected)
        self.assertEqual(samples, measure.draws(2, 3, 80))

    def test_median_and_sign(self):
        a, b, d = measure.summarize(self.data, ["x", "y"], 3, {}, measure.draws(2, 3, 40))
        self.assertEqual(len(a), 10)
        self.assertEqual(b[0]["on_us"], 130)
        self.assertEqual(d[0]["saved_us"], 2)
        self.assertEqual(d[0]["verdict"], "kpool")
        self.assertEqual(d[0]["within_difference_us"], 2)
        self.assertEqual(d[0]["joint_draws"], 27)
        self.assertEqual(d[0]["joint_faster"], 27)
        self.assertAlmostEqual(d[0]["joint_min_pct"], 200/140)
        self.assertAlmostEqual(d[0]["joint_max_pct"], 200/120)
        for z in self.data:
            self.data[z] = (70, 100 + (z[1] == "kpool") * .5)
        d = measure.summarize(self.data, ["x", "y"], 3, {}, measure.draws(2, 3, 40))[2]
        self.assertLess(d[0]["high"], 0)
        self.assertEqual(d[0]["verdict"], "open")
        self.assertEqual(d[1]["verdict"], "open")

    def test_missing_cluster(self):
        self.data.pop(("x", "kplus", 4))
        with self.assertRaises(ValueError):
            measure.summarize(self.data, ["x", "y"], 3, {}, [])

    def test_fee_and_units(self):
        f = mixcheck.fees()
        self.assertEqual(f["kfixed"], 0)
        self.assertEqual(f["kplus"], F("357.1179787"))
        self.assertEqual(f["klinear"]-f["kplus"], F("0.0457808"))
        with TemporaryDirectory() as td:
            rows = [dict(mode="test", pct=0, baseline="kfixed", build="kplus",
                         saved_us=x, verdict="open") for x in (2, 0, -1)]
            fees = measure.costs(rows, Path(td))
            self.assertAlmostEqual(fees[0]["break_even_million"], float(f["kplus"] / 2))
            self.assertAlmostEqual(fees[0]["at_100M_s"], 200-float(f["kplus"]))
            self.assertIsNone(fees[1]["break_even_million"])
            self.assertIsNone(fees[2]["break_even_million"])
            bills = measure.costs([{**rows[0], "baseline":"native", "build":b}
                                  for b in ("kfixed", "kplus", "klinear")], Path(td))
            self.assertEqual(bills[0]["at_100M_s"], 200)
            self.assertEqual(bills[1]["at_100M_s"], fees[0]["at_100M_s"])
            self.assertAlmostEqual(bills[2]["setup_s"], float(f["klinear"]))

    def test_regret_by_enumeration(self):
        cases = ["a","b","c","d"]
        builds = measure.BUILDS
        grid = (0, 50, 100)
        t = {(c,w,b): SCALE*(1 + ((3+i)*(w+7)*(1+j))%13)
             for i,c in enumerate(cases) for j,b in enumerate(builds) for w in grid}
        mat = mixcheck.assignment(t, cases, builds, 50, grid)
        charge = {b:F(v,100) for b,v in mixcheck.fees().items()}
        out = mixcheck.robust(t, cases, builds, mat, charge)
        brute = {b:F(0) for b in builds}
        for p in product(grid, repeat=4):
            if sum(p) != 200:
                continue
            totals = {b:charge[b]+F(sum(t[c,w,b] for c,w in zip(cases,p)),4*SCALE)
                      for b in builds}
            for b in builds:
                brute[b] = max(brute[b], totals[b]-min(totals.values()))
        self.assertEqual({b:v[0] for b,v in out.items()}, brute)


class RecordTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = records.manifest()["rfirst"]
        with tarfile.open(records.ARCHIVE) as t:
            cls.spec = json.load(t.extractfile("results/rfirst/schedule.json"))
            cls.row = json.load(t.extractfile("results/rfirst/0000.json"))

    def test_platform(self):
        import verify
        path = records.ROOT / "platform.txt"
        check = verify.check_builds
        binaries = self.spec["binaries"]
        cli = self.row["cli_sha"]
        check(path, binaries, cli)
        for build in binaries:
            with self.assertRaises(ValueError):
                check(path, {**binaries, build: "other"}, cli)
        with self.assertRaises(ValueError):
            check(path, binaries, "other")

    def test_receipt_identity(self):
        records.receipt(self.row, self.spec, 0, self.sql)
        for key in ["case", "arm", "binary_sha", "postgres", "workbench", "source_sha", "stage"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                records.receipt({**self.row, key:"changed"}, self.spec, 0, self.sql)

    def test_result_and_order(self):
        for name in ("result", "order", "status"):
            r = copy.deepcopy(self.row)
            if name == "result":
                r["result"]["keys"][0][-1] = None
            if name == "status":
                r["wb"]["exit_code"] = 1
            if name == "order":
                r["catalog"]["steps"]["perf"]["batches"][0][2] = 1
            with self.subTest(name=name), self.assertRaises(ValueError):
                records.receipt(r, self.spec, 0, self.sql)
                allocperf.check_client(r["catalog"]["steps"]["perf"], r["build"], name)

    def test_extra_file(self):
        with TemporaryDirectory() as td:
            f = Path(td)/"test.gz"
            with tarfile.open(f, "w:gz") as t:
                item = tarfile.TarInfo("unexpected.json")
                item.size = 2
                t.addfile(item, io.BytesIO(b"{}"))
            with self.assertRaises(ValueError):
                records.unpack(f, Path(td), {})


if __name__ == "__main__":
    unittest.main()
