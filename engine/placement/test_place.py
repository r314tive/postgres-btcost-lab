from itertools import product
import unittest

import positions as p
import check_place as check
import placement_stats as ps
import make_client
import at_release as pre


class AssignmentTest(unittest.TestCase):
    def test_mask(self):
        for e,r in product(range(6),range(12)):
            cpus = [1,3,7,9,10,12]
            shared = p.allowed(cpus,"four",e,r,0,False)
            for name,count in (("together",4),("across",0),("half",2)):
                c,b = ([p.allowed(cpus,name,e,r,w,j)[0] for w in range(4)] for j in (0,1))
                self.assertEqual(sorted(c),shared)
                self.assertEqual(sorted(b),shared)
                self.assertEqual(sum(x==y for x,y in zip(c,b)),count)
            for name,expected in (("one",True),("apart",False)):
                a,b = (p.allowed(cpus,name,e,r,0,j) for j in (0,1))
                self.assertEqual(a==b,expected)

    def test_schedule(self):
        files = p.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in p.STAGES.items()}
        self.assertEqual(jobs.pop("tcheck"),8)
        self.assertEqual(sum(jobs.values())*128*960,70778880)
        for e,r in product(range(6),range(12)):
            self.assertCountEqual(p.order(e,r),range(8))
            for m,a in product(range(2),repeat=2):
                seq = [h for i,j,_,h,_ in p.study.design(1,e,r,4) if (i,j)==(m,a)]
                self.assertCountEqual(seq,range(4))

    def test_location(self):
        r = [dict(cpus=[1],backend_cpus=[3])]
        w = [[0]*12+[1,3,1,3]]
        info = check.locations(r,w,960)
        self.assertEqual((info["stable"],info["stable_together"]),(1,0))
        w[0][15]=1
        with self.assertRaises(ValueError):
            check.locations(r,w,960)
        r[0]["backend_cpus"]=[1,3]
        with self.assertRaises(ValueError):
            check.locations(r,w,960)
        w[0][11]=2
        info = check.locations(r,w,960)
        self.assertEqual(info["migrations"],2/960)
        self.assertEqual((info["together_before"],info["together_after"]),(0,1))
        self.assertEqual((info["stable"],info["stable_together"]),(0,0))

    def test_program(self):
        src = make_client.program()
        self.assertEqual(src.count(b"last_cpu(pid)"),1)
        self.assertIn(b"stats[MAX_READERS][12]",src)
        self.assertIn(b"calls=960/n;",src)
        self.assertNotIn(b"3840",src)

    def test_side_clocks(self):
        w = [[60,0,240000],[60,0,720000],[60,0,480000],[60,240000,720000]]
        self.assertEqual(check.sides(w),dict(ab=2.0,cd=2.0,cd_last=.5,ties=1,packed_last=0))
        w[3][0] = 240
        self.assertEqual(check.sides(w)["packed_last"],.5)
        w[3][2] += 240000
        self.assertEqual(check.sides(w),dict(ab=2.0,cd=2.5,cd_last=1.0,ties=0,packed_last=1))

    def test_release(self):
        def read(x):
            w = [[60,0,10+i]+[0]*9+[i,i if i<x else 5] for i in range(4)]
            return dict(elapsed=100-4*x,**pre.readings(w,100-4*x))
        trial = [read(i) for i in range(5)]
        self.assertAlmostEqual(pre.slope(trial),-4.0)
        self.assertEqual(pre.last(trial),dict(blocks=20,mixed=12,share=.5,last=1.0))
        self.assertIsNone(pre.last([trial[0],trial[-1]])["last"])
        with self.assertRaises(ValueError):
            pre.slope([trial[2]]*4)

    def test_release_contrast(self):
        index = {}
        for rep,m,b in product((0,1),("even","packed"),("kpool","kfixed")):
            v = (9 if rep else 4) if (b,m)==("kfixed","packed") else 1
            index["case","A",rep,m,b] = {"elapsed":v}
        self.assertEqual(pre.contrast(index,"case","A","elapsed"),5)

    def test_paired_placement_changes(self):
        class Data:
            def __init__(self,n):
                self.n = n

            def difference(self,base,build,arm):
                return tuple(self.n*{"A":1,"B":3,"B-A":2}[arm]+i for i in range(6))

        rows = list(ps.shifts(dict(half=Data(1),together=Data(2),across=Data(5))))
        self.assertEqual(len(rows),9)
        self.assertEqual([r["change"] for r in rows],[-3,-1,-2,9,3,6,-12,-4,-8])
        for r in rows:
            self.assertEqual((r["change_lo"],r["change_hi"]),(r["e1"],r["e6"]))

    def test_pairing(self):
        rows = []
        axes = (range(8),range(6),p.study.CASES,p.BUILDS,("even","packed"),"AB",range(2))
        for i,e,case,b,m,a,r in product(*axes):
            name = p.POLICIES[i]
            cost = 25.0 if name in ("across","apart") else 10.0
            gain = 0 if a=="A" or b!="kfixed" else 1+(m=="packed")*(1+2*r)
            data = dict.fromkeys(ps.LOCATION+("client","backend","client_wait","backend_wait",
                                              "start","gap","reply","monitor","last_hot"),0)
            wall = cost+e-gain
            rows.append(dict(policy=name,stage=f"t{e+1}",case=case,build=b,mode=m,arm=a,
                             ab=20,cd=40,cd_last=.75,ties=0,
                             hot_together_last=.25,hot_across_last=1.,
                             rep=r,elapsed=wall,work=wall,hot_together=wall-1,hot_across=wall+1,**data))
        tables = dict(ps.tables(rows))
        self.assertEqual(len(tables["sides"]),18)
        for block in tables["sides"]:
            self.assertEqual((block["cd_last"],block["diff"],block["blocks"]),(72,20,96))
        self.assertEqual(tables["placement"][0]["change"],15)
        self.assertEqual(tables["half"][-1]["change"],2)
        self.assertEqual(tables["half"][-1]["last_together"],.25)
        self.assertEqual(tables["half"][-1]["last_across"],1.)
        for r in tables["spread"]:
            if r["mode"]=="D":
                self.assertEqual(r["estimate"],0 if r["arm"]=="A" else 2)
                self.assertEqual(r["mean_absolute"],0 if r["arm"]=="A" else 2)


if __name__=="__main__":
    unittest.main()
