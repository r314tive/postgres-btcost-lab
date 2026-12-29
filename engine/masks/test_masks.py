from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import boundary

import masks as f
import check_masks as check


class MaskTest(unittest.TestCase):
    def test_figure(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            grid = [(k,n) for k,n in product((2,4,6),range(1,5))]
            stock = root/"stock.csv"
            data = "cpus,readers,metric,value\n"+"".join(
                f"{k},{n},queue,{n*k}\n" for k,n in grid)
            stock.write_text(data)
            (root/"interactions.csv").write_text("cpus,readers,pairs,arm,mean_absolute\n"+"".join(
                f"{k},{n},all,B,{k*n*.5}\n" for k,n in grid))
            chart = ET.fromstring(boundary.plot(boundary.read(root)))
            for name in ("queue","spread"):
                self.assertEqual(len(chart.findall(f".//{{*}}rect[@class='{name}']")),12)
            for bad in (data.split("6,4,queue")[0],data+"6,4,queue,5\n",
                        data.replace("6,4,queue,24","6,4,queue,nan")):
                stock.write_text(bad)
                with self.assertRaises(ValueError):
                    boundary.read(root)

    def test_schedule(self):
        files = f.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in f.STAGES.items()}
        self.assertEqual(jobs.pop("mcheck"),6)
        self.assertEqual(sum(jobs.values())*192*960,79626240)
        cpus = [1,3,7,9,10,12]
        for e,r in product(range(6),range(12)):
            self.assertCountEqual(f.order(e,r),range(12))
            for i,pol in enumerate(f.POLICIES):
                n = f.readers(i)
                shift = (e+r)%6
                self.assertEqual(n,int(pol[-1]))
                for w,b in product(range(n),range(2)):
                    expected = [cpu for k,cpu in enumerate(cpus) if (k-shift)%6<2*(1+i//4)]
                    self.assertEqual(f.allowed(cpus,pol,e,r,w,b),expected)
        src = f.program()
        self.assertIn(b"k<2*(1+policy/4)",src)
        self.assertIn(b"argc!=16",src)

    def test_disagreement(self):
        # Opposite signs on adjacent histories must not cancel.
        x = tuple((1-2*(c%2))*(e+1)*r for e,c,r in product(range(6),range(12),range(2)))
        self.assertEqual(check.by_order(x),(1,2,3,4,5,6))
        with self.assertRaises(ValueError):
            check.by_order(x[:-1])

    def test_increment(self):
        g = {(k,n,a):(2,)*6 for k,n,a in product((2,4,6),range(1,5),"AB")}
        g[4,3,"B"] = (4,5,4,5,4,5)
        g[6,3,"B"] = (3,4,3,4,3,4)
        data = {(r["cpus"],r["arm"]):r for r in check.spread(g)}
        row = data[4,"B"]
        self.assertEqual((row["before"],row["after"],row["other_cpus"]),(2,3,6))
        self.assertEqual((row["change"],row["other_change"]),(2.5,1.5))
        self.assertEqual((row["difference"],row["difference_lo"],row["difference_hi"]),(1,1,1))
        self.assertEqual(data[4,"A"]["difference"],0)
        self.assertIsNone(data[6,"B"]["difference"])
        self.assertEqual(data[6,"B"]["change"],-1.5)

    def test_same_plan(self):
        cell = {}
        for a,m,e,c,r in product("AB",check.MODES,check.EPOCHS,check.CASES,(0,1)):
            cost = e*(1+2*r) if a=="B" and m=="packed" else 0
            cell["native",a,m,e,c,r] = {"elapsed":10+cost}
        result = check.same_plan(cell)
        self.assertEqual((result["even"],result["packed"],result["d"]),(0,-7,-7))
        self.assertEqual((result["d1"],result["d6"]),(-2,-12))
        self.assertEqual((result["g1"],result["g6"]),(2,12))
        self.assertEqual((result["mean_absolute"],result["next_five"]),(7,8))

    def test_subtract_original(self):
        cell = {}
        for a,b,m,e,c,r in product("AB",("kfixed","kpool"),check.MODES,
                                   check.EPOCHS,check.CASES,(0,1)):
            drift = e*5*(m=="packed" and b=="kfixed")
            shift = 2*(m=="packed" and a=="B" and b=="kpool")
            cell[b,a,m,e,c,r] = {"elapsed":10+drift+shift}
        row,g = check.comparison(cell,"B-A","elapsed")
        self.assertEqual((row["d"],row["d_lo"],row["d_hi"]),(2,2,2))
        self.assertEqual(g,(0,)*6)
        with self.assertRaises(ValueError):
            check.comparison(cell,"A-B","elapsed")

    def test_grid(self):
        def rows():
            for e,p,b,m,a,c,r in product(range(1,7),f.POLICIES,f.BUILDS,
                                         ("even","packed"),"AB",f.study.CASES,(0,1)):
                n = int(p[-1])
                time = 10+(b=="kpool" and m=="packed" and a=="B")*(1+2*r)
                wait = 4 if 2*n>int(p[0]) else 1
                yield dict(policy=p,n=n,build=b,mode=m,arm=a,stage="m"+str(e),case=c,rep=r,
                           elapsed=time,early=time,later=time,client=4,backend=5,
                           client_wait=wait,backend_wait=0,early_queue=wait,later_queue=wait,
                           gap=0,monitor=0,migrations=0,together_before=0,together_after=0)
        data = list(rows())
        result = dict(check.tables(data))
        self.assertEqual(len(result["stock"]),144)
        self.assertEqual(len(result["spread"]),6)
        self.assertEqual(len(result["same"]),12)
        self.assertEqual(len(result["adjusted"]),12)
        for row in result["adjusted"]:
            self.assertEqual((row["d"],row["mean_absolute"]),(2,2))
        for row in result["same"]:
            self.assertEqual((row["d"],row["mean_absolute"]),(0,0))
        for row in result["spread"]:
            self.assertEqual(row["change"],0)
            self.assertEqual(row["first"],2 if row["arm"]=="B" else 0)
        self.assertEqual([x["change"] for x in result["boundaries"]],[3]*3)
        for x in result["interactions"]:
            self.assertEqual(x["d"],2 if x["arm"]=="B" else 0)
            self.assertEqual(x["mean_absolute"],x["d"])
        with self.assertRaises(ValueError):
            check.index(data[:-1])


if __name__=="__main__":
    unittest.main()
