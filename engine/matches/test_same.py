from unittest import TestCase

import refresh
import same
from test_refresh import fixture


class Count(TestCase):
    def test_subtraction_and_fee(self):
        frame = refresh.prepare(*fixture())
        raw = frame["local"]
        for u,n,gain in ((473,128,5),(715,128,1),(473,129,2),(715,129,1)):
            for x in raw[u][n]["with"]:
                x["packed"]["live"] = 19-gain
                if u==473 and n==128:
                    x["fee"] += 3000
                    x["packed"]["original"] -= 1
        table = {r["basis"]:r for r in same.rows(frame) if r["mix"]=="packed" and r["contrast"]=="128-129"}
        self.assertAlmostEqual(table["live"]["us"],2.97)
        self.assertAlmostEqual(table["original minus live"]["us"],1.97)
        self.assertEqual(table["live"]["route_misses"],12)
        self.assertEqual(table["original minus live"]["at_least_one"],1)

    def test_first_two_schedules_excluded(self):
        frame = refresh.prepare(*fixture(("default","poll")))
        for observations in frame.values():
            for i,rec in enumerate(observations[473][128]["with"]):
                rec["packed"]["live"] += 10 if i<2 else -0.5
        for r in same.rows(frame):
            if r["at_least_one"]!="":
                self.assertEqual((r["r1"],r["r2"],r["schedules"]),("","",4))
                self.assertAlmostEqual(r["us"],.5)
                self.assertEqual(r["at_least_one"],0)
        with self.assertRaises(ValueError):
            same.summarize([1,2,3])
