from itertools import product
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import copy
import json
import unittest

import study
import estimate as est
import launch
import records
import verify


class StudyTest(unittest.TestCase):
    def test_schedule(self):
        plan = list(study.planned())
        self.assertEqual(len(plan),21)
        self.assertEqual(sum(r[1] for r in plan if r[0] in study.CONTROLS),26)
        timed = [r for r in plan if r[0] in study.TIMED]
        self.assertEqual(sum(r[1] for r in timed),1872)
        self.assertEqual(sum(r[2] for r in timed),239616)
        self.assertEqual(sum(r[3] for r in timed),256573440)
        groups = [s for _,seq in verify.archive_sets() for s in seq]
        self.assertEqual(groups,list(launch.stages()))
        self.assertEqual(sorted(groups),sorted(study.STAGES))

    def test_work_and_rotation(self):
        for profile,epoch,rank in product(range(3),range(6),range(12)):
            for code,n,calls,policy in study.groups(profile,epoch,rank):
                self.assertEqual(calls*n,3840 if policy=="long" else 960)
                seen = set()
                for mode,arm,pair,hot,first in study.design(profile,epoch,rank,n):
                    k = study.counts(n,calls,mode,hot)
                    self.assertEqual(sum(k),n*calls*[1,1,0,4][mode]//4)
                    self.assertTrue(all(0<=v<=calls for v in k))
                    if mode==1:
                        self.assertEqual(sum(x>0 for x in k),(n+3)//4)
                    seen.add((mode,arm,pair))
                self.assertEqual(len(seen),[32,16,8][profile])
        for e,r in product(range(6),range(12)):
            four=verify.allowed([2,4,6,9,13,16],"four",r,e,0)
            pairs=[verify.allowed([2,4,6,9,13,16],"paired",r,e,w)[0] for w in range(4)]
            self.assertEqual(four,sorted(pairs))

    def test_elapsed_includes_last_reply(self):
        samples = [[0,1000,7000,9],[5,2000,9000,3]]
        d = verify.measure(11000,0,samples,10,1)
        self.assertEqual([d[k] for k in verify.CLOCKS],[1.10,.15,.65,.10,.20])
        self.assertEqual(d["last_hot"],1)
        self.assertEqual(d["last_first"],1)
        self.assertNotIn("monitor",d)

    def test_exact_interval(self):
        a,b = (-7,0,2,2,11,26),(40,22,32,14,55,17)
        draws = list(product(range(6),repeat=6))
        self.assertEqual(len(draws),46656)
        self.assertEqual(len(est.WEIGHTS),462)
        for base in (None,b):
            def value(ix):
                num = fsum(a[i] for i in ix)
                return num/6 if base is None else 100*num/fsum(b[i] for i in ix)
            ordered = sorted(map(value,draws))
            point,lo,hi = est.interval(a,base)
            self.assertAlmostEqual(point,value(range(6)))
            self.assertAlmostEqual(lo,ordered[1166])
            self.assertAlmostEqual(hi,ordered[45489])

    def test_rule(self):
        for sign,label in ((1,"packed"),(-1,"even")):
            lo,hi = sorted([.15*sign,.6*sign])
            self.assertEqual(est.decision(.2*sign,sign,lo,hi),label)
            self.assertEqual(est.decision(.2*sign,.99*sign,lo,hi),"open")
            self.assertEqual(est.decision(.2*sign,sign,-.01,.5),"open")
        self.assertEqual(est.decision(1,1,0,2),"open")


class ControlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sql = study.frozen()
        checks = {s:sql[s] for s in study.CONTROLS}
        cls.inputs = {}
        with TemporaryDirectory() as work:
            folder = Path(work)
            records.unpack(study.HERE/"runs/checks.tar.gz",folder,checks,study.STAGES)
            cls.total = len(list(verify.verify(folder,checks,folder/"audit")))
            for stage in checks:
                row = json.loads((folder/"results"/stage/"0000.json").read_bytes())
                job = [row[k] for k in ("case","arm","build","rep")]
                cls.inputs[stage] = (job,row["catalog"]["steps"]["scale"])

    def test_control_count(self):
        self.assertEqual(self.total,832)

    def reject(self,stage,mutate):
        job,data = self.inputs[stage]
        changed = copy.deepcopy(data)
        mutate(changed["groups"][0])
        with self.assertRaises(ValueError):
            list(verify.client(changed,stage,job))

    def test_corrupt_work(self):
        def wrong_timing(g):
            g["blocks"][0][7][2] = g["blocks"][0][5]+1
        def wrong_key(g):
            g["blocks"][3][7][0] += 1
        def bad_pid(g):
            g["blocks"][1][7][3] = g["blocks"][0][7][3]
        self.reject("wcheck",wrong_timing)
        self.reject("pcheck",wrong_key)
        self.reject("scheck",bad_pid)
        self.reject("scheck",lambda g:g["blocks"].pop())

    def test_corrupt_session(self):
        def missing_stat(g):
            g["blocks"][0][7][4]=0
        def wrong_count(g):
            g["workers"][0]["sessions"][0]["counts"][1][0][0]-=1
        def wrong_plan(g):
            g["workers"][0]["sessions"][0]["plans"][0][0]["Plan"]["Index Name"]="acct_ver"
        self.reject("pcheck",lambda g:g["workers"][0]["cpus"].pop())
        self.reject("wcheck",missing_stat)
        self.reject("wcheck",wrong_count)
        self.reject("wcheck",wrong_plan)


if __name__ == "__main__":
    unittest.main()
