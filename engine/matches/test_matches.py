from itertools import product
from unittest import TestCase

import check_matches as h


class Checks(TestCase):
    def example(self,slope=1):
        times = {16:1.75,64:.25,112:-1.25}
        return [dict(stage=s,updates=u,entries=v,mix=m,predicted=1,
                     **{k:slope*times[v] for k in h.FIELDS}) for s,u,v,m in
                product(h.ROUNDS,h.UPDATES,h.ENTRIES,h.MIXES)]

    def test_endpoints(self):
        def first(data):
            return next(h.predictions({"local":data}))
        data = self.example()
        r = first(data)
        self.assertEqual((r["drop"],r["midpoint"],r["path_ok"]),(3,0,1))
        self.assertEqual(first(self.example(.75))["drop_ok"],1)
        self.assertEqual(first(self.example(-1))["drop_ok"],0)
        data[0]["predicted"] = 0
        for d in data:
            if d["entries"]==64:
                d["within"] += 1
        self.assertEqual((first(data)["midpoint_ok"],first(data)["path_ok"]),(0,0))
        self.assertRaisesRegex(ValueError,"incomplete schedule",first,data[1:])
        self.assertRaisesRegex(ValueError,"repeated cell",first,data+[data[0]])

    def test_paired(self):
        data = {"default":self.example(),"poll":self.example(1.25)}
        row = next(r for r in h.series(data) if r["setting"]=="default-poll" and
                   r["measure"]=="within" and r["contrast"]=="drop")
        self.assertEqual(row["positive"],0)
        for k in ("us","us_lo","us_hi","r2","r6"):
            self.assertEqual(row[k],-.75)

    def test_order(self):
        def time(v):
            return dict(monotonic_ns=v,utc=f"2026-02-01T04:30:{v:02d}+00:00")
        keys = [(s,k) for s,o in zip(h.STAGES,("DP","DP","PD","PD","DP","DP","PD")) for k in o]
        points = {k:(time(i*2),time(i*2+1)) for i,k in enumerate(keys)}
        h.sequence(points)
        points["v5","D"] = points["v6","P"]
        self.assertRaisesRegex(ValueError,"boot order",h.sequence,points)

    def test_prior(self):
        self.assertEqual([round(x["drop"],3) for x in h.earlier()],[3.498,1.335,3.616,1.613])
