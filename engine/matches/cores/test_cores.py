from unittest import TestCase

import check_cores as c
from core_masks import order


class Contrasts(TestCase):
    def test_per_schedule_ratio(self):
        data = {}
        for stage,setting in order():
            if stage=="check":
                continue
            base = 1 if int(stage)%2 else 4
            add = {"P3":1,"D3":.5,"D6":0,"P6":0}[setting]
            for mix in c.MIXES:
                data[setting,"v"+stage,mix] = dict(native=base+add,live=base,against_stock=add)
        rows = {(r["measure"],r["contrast"]):r for r in c.series(data) if r["mix"]=="packed"}
        r = rows["native","P_relative"]
        self.assertAlmostEqual(r["value"],62.5)
        self.assertEqual((r["r1"],r["r2"],r["positive"]),(100,25,6))
        self.assertAlmostEqual(rows["native","P-D_relative"]["value"],31.25)
        self.assertEqual(rows["native","P-D_relative"]["unit"],"points")
        self.assertEqual(rows["against_stock","P-D_difference"]["value"],.5)
        data["D6","v1","packed"]["native"] = 0
        with self.assertRaisesRegex(ValueError,"positive"):
            list(c.series(data))

    def test_fraction_of_each_boot(self):
        obs = {}
        for i,t in enumerate(c.ROUNDS):
            for mix in c.MIXES:
                for s in c.SETTINGS:
                    base = 1 if i%2 else 4
                    saved = .5 if s=="P6" else .25*base
                    obs[s,t,mix] = dict(native=base,live=base-saved)
        rows = list(c.shares(obs))
        self.assertEqual(len(rows),24)
        idx = {r["contrast"]:r for r in rows if r["mix"]=="packed"}
        self.assertEqual(idx["P6"]["value"],31.25)
        diff = idx["P_difference"]
        self.assertEqual((diff["r1"],diff["r2"],diff["value"]),(12.5,-25,-6.25))
        self.assertEqual((diff["positive"],diff["unit"]),(3,"points"))
        obs["D3","v1","even"]["live"] = 0
        with self.assertRaisesRegex(ValueError,"positive times"):
            list(c.shares(obs))

    def test_boot_order(self):
        def time(n):
            return dict(monotonic_ns=n,utc=f"2026-01-02T10:00:{n:02d}+00:00")
        a = {key:(time(2*i),time(2*i+1)) for i,key in enumerate(order())}
        c.check_order(a)
        a["2","P6"] = a["1","D3"]
        with self.assertRaisesRegex(ValueError,"boot order"):
            c.check_order(a)
        a.pop(("check","D3"))
        with self.assertRaisesRegex(ValueError,"all boots"):
            c.check_order(a)
