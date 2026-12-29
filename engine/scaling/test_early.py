from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import json
import unittest

import early
import records
import study


class OrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sql = study.frozen()
        one = {s:sql[s] for s in ("w1","p1","s1")}
        with TemporaryDirectory() as work:
            folder = Path(work)
            records.unpack(study.HERE/"runs/01.tar.gz",folder,one,study.STAGES)
            rows = list(early.rows(folder,one))
            cls.rows = {(r["stage"],r["policy"],r["pair"],r["first"]):r for r in rows}
            cls.seq = list(early.sequence(folder,one))
            cls.direct = []
            for f in (folder/"results/w1").glob("0*.json"):
                r = json.loads(f.read_bytes())
                if r["build"] not in ("kfixed","kpool"):
                    continue
                sign = 1 if r["build"]=="kpool" else -1
                block, = [g for g in r["catalog"]["steps"]["scale"]["groups"] if g["n"]==4]
                for mode,arm,i,_,_,ns,*_ in block["blocks"]:
                    if mode<2 and arm:
                        cls.direct.append((i,sign*(2*mode-1)*ns))

    def test_block_positions(self):
        self.assertEqual(len(self.seq),32+16*6)
        for r in self.seq:
            self.assertEqual(r["blocks"],24)
            self.assertIsNone(r["before"])
            self.assertGreaterEqual(r["elapsed"],r["gap"])
            self.assertEqual(r["cpu"] is None,r["policy"]=="plain")

    def test_from_parent_clock(self):
        self.assertEqual(len(self.rows),7*6*3)
        self.assertEqual(len(self.direct),12*2*2*4*2)
        for label,indices in early.PAIRS:
            row = self.rows["w1","wide",label,"both"]
            d = sum(x for i,x in self.direct if i in indices)/(24*len(indices)*960000)
            self.assertAlmostEqual(d,row["d"])
            self.assertLessEqual(row["abs_mean"],row["abs_single"]+1e-12)
            self.assertIsNone(row["at_start"])

    def test_partitions(self):
        for k,r in self.rows.items():
            stage,policy,pair,first = k
            self.assertEqual(r["cpu"] is None,policy=="plain")
            if first=="both" and pair=="all":
                for col in ("even","packed","d","gap","d_gap","abs_single"):
                    def value(pair,arm):
                        return self.rows[stage,policy,pair,arm][col]
                    self.assertAlmostEqual(r[col],mean(value(i,"both") for i in "1234"))
                    self.assertAlmostEqual(r[col],mean(value("all",a) for a in "AB"))


if __name__=="__main__":
    unittest.main()
