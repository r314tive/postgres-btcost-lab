from itertools import product
import unittest

import study
import triples
import contrasts as ct


def example():
    # One unit of timing noise per epoch. Each reverse takes two units longer.
    for build,mode,arm,case,e,r in product(study.BUILDS,study.MODES,"AB",study.CASES,range(6),range(2)):
        gain = 0
        if build=="kfixed":
            if mode=="packed":
                gain = 4 if arm=="B" else 1
            if mode=="even" and arm=="B":
                gain = 2
        elapsed = 20 + e + 2*r - gain
        yield dict(stage=f"w{e+1}",policy="wide",n=4,calls=960,
                   build=build,mode=mode,arm=arm,case=case,rep=r,
                   paths="UUUU",elapsed=elapsed,work=elapsed-2,start=0,gap=2,reply=0,
                   backend=8,client=4,backend_wait=1,client_wait=2)


class EstimatesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=("width","wide",4,960)
        cls.cell=ct.Cell(cls.key,list(example()))

    def test_subtraction_and_denominator(self):
        for a,want in (("B",2),("A",1),("B-A",1)):
            row = self.cell.summary(*ct.TARGET,a)
            for k in ("d","d_lo","d_hi","work","median_d","e1","e6"):
                self.assertEqual(row[k],want)
            self.assertEqual(row["pct"],100*want/23.5)
            self.assertEqual(row["gap"],0)
        self.assertEqual(self.cell.pooled("cpu"),(12,)*6)
        self.assertEqual(self.cell.pooled("queue"),(3,)*6)

    def test_cost_of_packing(self):
        rows = {r["build"]:r for r in self.cell.loads()}
        self.assertEqual(rows["kpool"]["extra"],0)
        fixed = rows["kfixed"]
        self.assertEqual(fixed["extra"],-2)
        self.assertEqual(fixed["pct"],-200/21.5)
        self.assertEqual(fixed["packed"]-fixed["even"],fixed["extra"])

    def test_placement_matches_clusters(self):
        cells = {}
        for policy in study.SCHEDULING:
            seq = []
            key = ("pin",policy,4,3840 if policy=="long" else 960)
            for x in example():
                if x["build"]=="klinear" or x["mode"] not in ("packed","even"):
                    continue
                x["stage"] = "p"+x["stage"][1:]
                x["last_wait"]=x["monitor"]=1
                if policy=="paired":
                    x["elapsed"] += 1 if x["rep"] else -2
                seq.append(x)
            cells[key] = ct.Cell(key,seq)
        rows = list(ct.placement(cells))
        r = rows[0]
        self.assertEqual((r["left"],r["right"],r["metric"]),("paired","four","elapsed"))
        self.assertEqual((r["clusters"],r["lower_on_left"],r["change"]),(576,288,-.5))
        self.assertTrue(all(x["clusters"] is None for x in rows if x["metric"].startswith("D")))

    def test_compare_orders_before_averaging(self):
        rows = list(example())
        for r in rows:
            if (r["mode"],r["build"],r["arm"])==("packed","kfixed","B"):
                sign = (.25,-.25)[r["rep"]]
                if r["case"]==study.CASES[0]:
                    r["work"] += sign*int(r["stage"][1])
                    r["gap"] -= sign*int(r["stage"][1])
        cell = ct.Cell(self.key,rows)
        expect = tuple(.5*i/len(study.CASES) for i in range(1,7))
        for k in ("work","gap"):
            self.assertEqual(ct.disagreement(cell,"B",k),expect)
            self.assertEqual(ct.disagreement(cell,"A",k),(0,)*6)
        self.assertEqual(ct.disagreement(cell,"B","elapsed"),(0,)*6)

    def test_overlapping_subsets(self):
        rows = list(triples.run({self.key:self.cell}))
        self.assertEqual(len(rows),60)
        self.assertEqual(len({r["epochs"] for r in rows}),20)
        self.assertTrue(all(r["d"]==(2 if r["arm"]=="B" else 1) for r in rows))

    def test_aligned_epochs(self):
        self.assertEqual(self.cell.epochs("kpool","even"),(21,22,23,24,25,26))
        self.assertEqual(self.cell.epochs("kfixed","packed"),(17,18,19,20,21,22))
        self.assertEqual(self.cell.epochs("kfixed","even","B-A"),(-2,)*6)
        for series in (list(example())[1:], list(example())+[next(example())]):
            with self.assertRaises(ValueError):
                ct.Cell(self.key,series)

    def test_single_charge(self):
        d = dict(saved=2.0,saved_lo=-1.0,saved_hi=4.0)
        x = ct.project("kpool","kfixed",d)
        self.assertEqual((x["net_s"],x["net_lo"],x["net_hi"]),(200,-100,400))
        self.assertIsNone(x["break_even_m"])
        y = ct.project("kfixed","kplus",d)
        self.assertAlmostEqual(y["net_s"],200-357.1179787)
        self.assertAlmostEqual(y["break_even_m"],357.1179787/2)
        z = ct.project("kplus","klinear",d)
        self.assertAlmostEqual(z["net_s"],200-.0457808)
        d["saved"] = 0
        self.assertIsNone(ct.project("native","kplus",d)["break_even_m"])

    def test_median_first_within_history(self):
        seq = list(example())
        for row in seq:
            if row["stage"]=="w6" and row["build"]=="kpool" and row["mode"]=="packed":
                row["elapsed"] += 600
                row["gap"] += 600
        row = ct.Cell(self.key,seq).summary(*ct.TARGET,"B")
        self.assertEqual((row["d"],row["median_d"]),(102,2))
        self.assertEqual((row["gap"],row["work"]),(100,2))
        self.assertEqual(row["drop_epoch_min"],2)


if __name__=="__main__":
    unittest.main()
