from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import swap

import rotation as f
import rotate_stats as stats
import check_rotate as check
from rotation import q


def groups(e,rank):
    return [dict(rotation=shift,blocks=[[m,(a+shift)%4,p,h,t]
                                       for m,a,p,h,t in q.design(e,rank,4)])
            for shift in f.order(e,rank)]


class RotationTest(unittest.TestCase):
    def test_plot(self):
        with TemporaryDirectory() as work:
            path = Path(work)/"positions.csv"
            head = "build,mode,comparison,value,e1,e2,e3,e4,e5,e6\n"
            body = "".join(f"{b},packed,{a},"+",".join([str(v)]*7)+"\n"
                           for b in swap.HEADS for a,v in (("x",-.1),("y",.5)))
            path.write_text(head+body)
            svg = ET.fromstring(swap.plot(swap.read(path)))
            self.assertEqual(len(svg.findall(".//{*}path[@class='join']")),14)
            for s in ("",body+body,body.replace("0.5","nan",1),body.replace("0.5","0.1",1)):
                path.write_text(head+s)
                with self.assertRaises(ValueError):
                    swap.read(path)

    def test_schedule(self):
        files = f.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in f.STAGES.items()}
        self.assertEqual(jobs.pop("ycheck"),8)
        self.assertEqual(sum(jobs.values())*256*960,141557760)
        for e,block in product(range(6),range(3)):
            seq = [f.order(e,4*block+i) for i in range(4)]
            for slot in zip(*seq):
                self.assertCountEqual(slot,range(4))
            self.assertCountEqual([p for order in seq for p in zip(order,order[1:])],
                                  permutations(range(4),2))
            for rank in range(4*block,4*block+4):
                records = groups(e,rank)
                check.positions(records)
                for g in records:
                    for m,a in product(range(4),repeat=2):
                        hot = [b[3] for b in g["blocks"] if b[:2]==[m,a]]
                        self.assertCountEqual(hot,range(4))

    def test_wrong_position(self):
        for j in range(5):
            g = groups(1,2)
            v = g[0]["blocks"][13]
            v[j] = (v[j]+1)%4
            with self.assertRaises(ValueError):
                check.positions(g)

    def test_client(self):
        c = f.program()
        self.assertEqual(c.count(b"arm=(step[t]+p+rank+epoch+rotation)%ARMS"),1)
        self.assertIn(b"n=4;",c)
        self.assertIn(b"argc!=7",c)
        self.assertEqual(c.count(b"bindrow(statement,keys[i])"),1)

    def test_controls(self):
        def plan():
            return [{"Plan":{"Node Type":"Index Scan","Actual Loops":1,"Actual Rows":1,
                             "Index Name":"acct_u"}}]
        s = dict(plans=[plan() for _ in range(6)],
                 counts=[[[8,5],[11,5]],[[968,5],[2891,5]]])
        for build in ("kpool","native"):
            self.assertEqual(check.price.paths(s,build,240,240),"U")
        with self.assertRaises(ValueError):
            check.price.paths(s,"kfixed",240,240)
        s["plans"][1][0]["Plan"]["Route"] = "U"
        with self.assertRaises(ValueError):
            check.price.paths(s,"native",240,240)

    def test_effects(self):
        fake = []
        axes = (f.BUILDS,f.study.MODES,range(6),range(4),f.study.CASES,(0,1),q.ARMS)
        for b,m,e,i,c,r,a in product(*axes):
            value = 20+e+r+(b=="native")
            if b in ("kknown","kfixed") and a!="A":
                value -= 1+(m=="packed")
                if b=="kknown" and a=="C":
                    value -= 2
            # This nuisance is tied to an absolute position, before relabelling.
            value += 4*((ord(a)-ord("A")-i)%4==1)
            fake.append(dict(build=b,mode=m,stage=f"y{e+1}",rotation=i,case=c,
                             rep=r,arm=a,**dict.fromkeys(stats.FIELDS,value)))
        tables = dict(stats.tables(fake))
        v = {(r["rotation"],r["mode"],r["comparison"]):r["value"]
             for r in tables["comparisons"] if r["metric"]=="elapsed"}
        self.assertEqual(v[0,"packed","duplicate"],4)
        self.assertEqual(len(tables["positions"]),64)
        labels = {row["comparison"]:row["value"] for row in tables["positions"]
                  if row["build"]=="kfixed" and row["mode"]=="packed"}
        self.assertEqual(labels,dict(x=4,y=-4,label=0,position=4))
        for row in tables["arms"]:
            if row["build"]=="native":
                row["B"] += 1
        values = {row["comparison"]:row["value"] for row in stats.positions(tables["arms"])
                  if row["build"]=="native" and row["mode"]=="packed"}
        self.assertEqual(values,dict(x=5,y=-3,label=1,position=4))
        with self.assertRaises(ValueError):
            list(stats.positions(tables["arms"]*2))
        self.assertEqual(v["all","packed","duplicate"],0)
        self.assertEqual(v["all","packed","control"],0)
        self.assertEqual(v["all","packed","cost"],2)
        self.assertEqual(v["all","packed","adjusted"],2)
        self.assertEqual(v["all","packed","gross"],4)
        self.assertEqual(v["all","packed","net"],2)
        self.assertEqual(v["all","packed","against_stock"],3)
        self.assertEqual(v["all","packed","against_pool"],2)
        self.assertEqual(v["all","D","within"],1)
        self.assertEqual(v["all","D","against_pool"],1)
        with self.assertRaises(ValueError):
            stats.group(fake[:-1])


if __name__=="__main__":
    unittest.main()
