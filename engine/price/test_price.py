"""Check the arm order and the direction of each subtraction."""
from itertools import permutations, product
import unittest

import fixture as f
import make_known
import price_stats as ps
import check_price as check
import order
from fixture import study


class PriceTest(unittest.TestCase):
    def test_orders(self):
        for e,r,n in product(range(6),range(12),f.READERS):
            seq = list(f.design(e,r,n))
            self.assertEqual(len(seq),64)
            for m in range(4):
                order = [a for k,a,*_ in seq if k==m]
                self.assertEqual([sorted(order[i::4]) for i in range(4)],[list(range(4))]*4)
                neighbors = [(a,b) for i,(a,b) in enumerate(zip(order,order[1:])) if i%4!=3]
                self.assertCountEqual(neighbors,permutations(range(4),2))
                for a in range(4):
                    pairs = [(p,h,w) for k,t,p,h,w in seq if k==m and a==t]
                    self.assertEqual(pairs,[(p,(r+2*e+p)%n,(2*r+5*e+3*p)%n) for p in range(4)])

    def test_jobs(self):
        files = f.frozen()
        count = {s:len(files[s])*len(b)*r for s,(_,r,b) in f.STAGES.items()}
        self.assertEqual(count.pop("qcheck"),4)
        self.assertEqual(sum(count.values())*960*192,53084160)

    def test_positions_across_mixes(self):
        for m in range(4):
            seq = list(order.profile(order.positions(m)))
            self.assertEqual([x[-1] for x in seq],[18*int(m==j) for j in range(4)])
            for a,*counts,n in seq:
                self.assertEqual(sum(counts),288)
        _,b,_,d = order.profile(order.positions(1))
        self.assertEqual(b,("B",144,72,0,72,18))
        self.assertEqual(d,("D",0,72,144,72,0))

    def test_patch(self):
        base,diagnostic = (p.split(b"--- a/") for p in (make_known.BASE.read_bytes(),make_known.patch()))
        self.assertEqual(len(base),len(diagnostic))
        changed = [x.splitlines()[0] for x,y in zip(base,diagnostic) if x!=y]
        self.assertEqual(changed,[make_known.NODE])
        self.assertEqual(make_known.patch().count(b"+\t\tprice_select(s);"),1)

    def test_price(self):
        d = ps.split(20,18,14,16)
        self.assertEqual((d["gross"],d["cost"],d["saving"],d["duplicate"]),(6,3,3,2))
        d = ps.split(10,11,10,11)
        self.assertEqual((d["gross"],d["cost"],d["saving"]),(0,1,-1))

    def test_joint_estimates(self):
        fake = []
        axes = (f.READERS,study.MODES,f.BUILDS,study.CASES,range(6),range(2),f.ARMS)
        for n,m,b,case,e,r,a in product(*axes):
            value = dict(A=20,B=18,C=14 if b=="kknown" else 18,D=18)[a]
            if m=="even" and a=="A":
                value -= 1
            fake.append(dict(n=n,mode=m,build=b,case=case,stage=f"q{e+1}",rep=r,arm=a,
                             paths="V"*n,elapsed=value+e,backend=value,queue=.2,gap=1))
        counts = []
        for n,m,case in product(f.READERS,("only7","only8"),study.CASES):
            v = int(m=="only7" and case==study.CASES[0])
            hits = 100 if v else int(m=="only7" and case==study.CASES[1])
            counts.append(dict(case=case,readers=n,mode=m,live7=100,open7=hits,choose7=100*v,
                               live8=100,open8=0,choose8=0))
        tables = dict(ps.tables(fake,counts))
        self.assertEqual(len(tables["pure"]),24)
        for row in tables["pure"]:
            self.assertEqual([row[k] for k in ("gross","cost","net","control","original_net")],
                             [6,4,2,0,2])
            self.assertEqual(row["calls"],row["histories"]*100)
        self.assertEqual(ps.action(3,3,1),"mixed")
        with self.assertRaises(ValueError):
            ps.action(2,1,2)
        self.assertTrue(all(r["adjusted"]==4 for r in tables["adjusted"] if r["metric"]=="elapsed"))
        self.assertTrue(all(r["saving"]==1 for r in tables["packed_minus_even"] if r["metric"]=="elapsed"))
        with self.assertRaises(ValueError):
            ps.group(fake[:-1])

    def test_counters(self):
        def plan():
            return {"Node Type":"Index Scan","Actual Loops":1,"Actual Rows":1,
                         "Index Name":"acct_u"}
        def wrapped(replay):
            return {"Actual Loops":1,"Actual Rows":1,"Route":"U",
                    "Custom Plan Provider":"LabBatch","Native route":"U","Plans":[plan()],
                    "Decision":"recorded path" if replay else "native",
                    "Probe B":0,"First TIDs":-1,"V TIDs":-1,**dict.fromkeys(check.METERS+check.OPENS,0)}
        plans = [plan(),wrapped(False),wrapped(False),wrapped(True),wrapped(True),wrapped(False)]
        plans[-1].update(zip(check.METERS,(120,360,60,180)))
        s = dict(plans=[[{"Plan":p}] for p in plans],counts=[[[8,5],[11,5]],[[248,5],[731,5]]])
        self.assertEqual(check.paths(s,"kknown",60,60),"U")
        plans[-1]["Replay opens V 8"] = 1
        with self.assertRaises(ValueError):
            check.paths(s,"kknown",60,60)
        plans[-1]["Replay opens V 8"] = 0
        plans[-1]["Replay 8"] -= 1
        with self.assertRaises(ValueError):
            check.paths(s,"kknown",60,60)


if __name__=="__main__":
    unittest.main()
