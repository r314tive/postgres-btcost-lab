from itertools import product
import copy
import json
import tarfile
import unittest

import prepare as p
import check
import reader_stats as stats


class TimingTest(unittest.TestCase):
    def test_schedule(self):
        for j in range(4):
            self.assertEqual(check.expected("even", j),[60]*4)
            self.assertEqual(sum(check.expected("one",j)),240)
            self.assertEqual(check.expected("one",j)[j],240)
            self.assertEqual(sum(check.expected("only8",j)),0)
            self.assertEqual(sum(check.expected("only7",j)),960)
        for mode in range(4):
            for arm in (0,1):
                first = [i%4 for i in range(32) if (i//4+i%4)%4==mode and p.ORDER[i//4]==arm]
                self.assertEqual(sorted(first),list(range(4)))

    def test_units_and_direction(self):
        # Four workers combined take 20 µs per completed call in the reference.
        # Save 1 in even blocks and 3 when one reader gets the calls on key 7.
        data = {}
        for case,b,m,arm,r in product(stats.CASES,p.BUILDS,p.MODES,(0,1),range(6)):
            cost = 20
            if arm and b=="kfixed":
                cost -= {"even":1,"one":3}.get(m,0)
            data[case,b,m,arm,r] = cost * (stats.SCALE//2)
        draw = list(stats.samples(data))
        self.assertEqual(len(draw),2500)
        rows,means,placement,diffs = stats.analyse(data,draw)
        self.assertEqual(len(rows),240)
        self.assertEqual(len(means),20)
        self.assertEqual(len(placement),10)
        self.assertEqual(len(diffs),40)
        r, = [r for r in placement if (r["baseline"],r["build"])==stats.TARGET]
        self.assertEqual((r["d_us"],r["low_us"],r["high_us"]),(2,2,2))
        self.assertEqual((r["pct"],r["low"],r["high"]),(10,10,10))
        self.assertEqual(r["verdict"],"one")
        q, = [r for r in diffs if r["baseline"]=="native" and
              r["build"]=="kfixed" and r["mode"]=="one"]
        self.assertEqual(q["net_100M_s"],300)
        q, = [r for r in diffs if r["baseline"]=="native" and
              r["build"]=="kplus" and r["mode"]=="one"]
        self.assertAlmostEqual(q["net_100M_s"],-357.1179787)

    def test_original_plan_control(self):
        import control
        # The test build is already 1 us faster in A on 'one'. Switching
        # on B saves another 2 us. No effect with the work spread evenly.
        data = {}
        for b,m,arm,i in product(("kpool","kfixed"),("even","one"),(0,1),range(6)):
            time = 20 + i
            if (b,m)==("kfixed","one"):
                time -= 1+2*arm
            data["x",b,m,arm,i] = time*(stats.SCALE//2)
        for draw in product(stats.PAIRS,repeat=3):
            values = control.contrast(data,"x",draw,"kfixed")
            self.assertEqual(values,(3*stats.SCALE,stats.SCALE,2*stats.SCALE))
            self.assertEqual(control.contrast(data,"x",draw,"kpool"),(0,0,0))

    def test_pairing(self):
        self.assertEqual(stats.center([3,5,6,9,10,11]),15)
        self.assertEqual(stats.center([3,11]),14)
        with self.assertRaises(ValueError):
            stats.center([3])
        self.assertEqual(stats.decision(1,.01,1.4),"one")
        self.assertEqual(stats.decision(-1,-1.7,-.02),"even")
        self.assertEqual(stats.decision(1,0,1.6),"open")
        self.assertEqual(stats.decision(.99,.1,1.7),"open")
        self.assertEqual(stats.decision(-2,-3,.01),"open")

    def test_frozen_inputs(self):
        sql = p.frozen()
        self.assertEqual([len(x) for x in sql.values()],[2,12,12,12])
        self.assertEqual(sql["cfirst"],sql["csecond"])
        self.assertEqual(sql["cfirst"],sql["cthird"])


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A complete synthetic A/A run. Exercise the validator before
        # there is a measured archive and also with known timestamps.
        cls.build = "native"
        plan = {"Node Type":"Index Scan","Index Name":"acct_u",
                "Actual Loops":1,"Actual Rows":1}
        sessions = [dict(pid=10+i,counts=[[[8,5],[8,5]],[[968,5],[968,5]]],
                         plans=[[{"Plan":plan}],[{"Plan":plan}]]) for i in range(16)]
        blocks = []
        for j,arm in enumerate((0,1,1,0,1,0,0,1)):
            for first in range(4):
                mode = (j+first)%4
                counts = ([0]*4,[60]*4,[240*int(w==j//2) for w in range(4)],[240]*4)
                workers = [[k,1000+w*1000,97000+w*1000] for w,k in enumerate(counts[mode])]
                blocks.append([mode,arm,first,120000,*workers])
        cls.data = dict(n=240,source=p.client_hash(),libpq=200000,
                        sessions=sessions,blocks=blocks)

    def test_client(self):
        blocks = list(check.client(self.data,self.build,"first"))
        self.assertEqual(len(blocks),32)
        self.assertEqual(sum(b["mode"]=="even" for b in blocks),8)
        for b in blocks:
            self.assertEqual(b["elapsed_us"],0.125)
            self.assertEqual(b["worker_us"],0.4)
            self.assertEqual(b["start_spread_us"],3)
            self.assertEqual(b["overlap_pct"],77.5)
            self.assertEqual(b["signals_us"],21)
            self.assertEqual(b["paths"],"UUUU")

    def test_changes(self):
        for error in ("pid","arm","work","time","count","hash","extra"):
            data = copy.deepcopy(self.data)
            if error=="pid":
                data["sessions"][1]["pid"] = data["sessions"][0]["pid"]
            if error=="arm":
                data["blocks"][0][1] = 1
            if error=="work":
                data["blocks"][2][4][0] -= 1
            if error=="time":
                data["blocks"][1][4][2] = data["blocks"][1][3]+1
            if error=="count":
                data["sessions"][0]["counts"][1][0][0] -= 1
            if error=="hash":
                data["source"] = ""
            if error=="extra":
                data["blocks"].append(data["blocks"][0])
            with self.subTest(error=error), self.assertRaises(ValueError):
                list(check.client(data,self.build,error))

    def test_saved_sessions(self):
        for folder in (p.HERE,p.HERE/"repeat"):
            with tarfile.open(folder/"runs.tar.gz") as t:
                row = json.load(t.extractfile("results/cfirst/0000.json"))
            data = row["catalog"]["steps"]["readers"]
            blocks = list(check.client(data,row["build"],"first"))
            self.assertEqual(len(blocks),32)
            self.assertTrue(all(0 <= b["overlap_pct"] <= 100 for b in blocks))
            data["blocks"][0][3] = 0
            with self.assertRaises(ValueError):
                list(check.client(data,row["build"],"clock"))

    def test_non_overlapping_workers(self):
        data = copy.deepcopy(self.data)
        data["blocks"][0][-1][1] = 99000
        blocks = list(check.client(data,self.build,"late"))
        self.assertEqual(blocks[0]["overlap_pct"],0)
        self.assertEqual(blocks[0]["elapsed_us"],0.125)
        self.assertEqual(len(blocks),32)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            stats.collect([])


if __name__=="__main__":
    unittest.main()
