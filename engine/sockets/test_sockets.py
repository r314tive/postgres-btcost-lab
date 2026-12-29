from collections import Counter
from copy import deepcopy
from itertools import product
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import clients

import sockets as f
import check_sockets as check
import socket_stats as stats


def sessions(j):
    result = []
    for i in range(4):
        pair = []
        for m in range(2):
            plan = {"Node Type":"Index Scan","Actual Loops":1,"Actual Rows":1,
                    "Index Name":"acct_u"}
            pair.append(dict(pid=101+2*i+m,plans=[[{"Plan":plan}]]*2,
                             counts=[[[8,5]]*2,[[968,5]]*2]))
        result.append(dict(pid=201+i%j,cpus=list(range(6)),sessions=pair))
    return result


def workers(j,method):
    return [[60,1,960000-i*1000,101+2*i,*([18000,1200,12] if i<j else [0]*3),
             24000,3000,6,240,240,240 if i<j and method=="poll" else 0]
            for i in range(4)]


class SocketsTest(unittest.TestCase):
    def test_figure(self):
        with TemporaryDirectory() as work:
            folder = f.Path(work)
            stock = folder/"stock.csv"
            seq = [f"{k},{j},{method}," for k,j,method in f.GROUPS]
            header = "cpus,clients,method,"
            data = header+"metric,value\n"+"".join(
                key+metric+",1\n" for key in seq for metric in ("elapsed","queue"))
            stock.write_text(data)
            (folder/"interactions.csv").write_text(header+"comparison,g\n"+"".join(
                key+"choice,2\n" for key in seq))
            chart = ET.fromstring(clients.draw(clients.read(folder)))
            for key in ("wait","spread","time"):
                self.assertEqual(len(chart.findall(f".//{{*}}rect[@class='{key}']")),8)
            for bad in (data+seq[0]+"queue,1\n",data.replace("queue,1","queue,nan",1),
                        data.replace("4,blocking","0,blocking"),data.split(seq[-1])[0]):
                stock.write_text(bad)
                with self.assertRaises(ValueError):
                    clients.read(folder)

    def test_schedule(self):
        files = f.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in f.STAGES.items()}
        self.assertEqual(jobs.pop("zcheck"),6)
        self.assertEqual(sum(jobs.values())*128*960,53084160)
        slots,adjacent = Counter(),Counter()
        for e,r in product(range(6),range(12)):
            seq = f.order(e,r)
            self.assertCountEqual(seq,range(8))
            slots.update(enumerate(seq))
            adjacent.update(zip(seq,seq[1:]))
        self.assertEqual((len(slots),set(slots.values())),(64,{9}))
        self.assertEqual((len(adjacent),set(adjacent.values())),(56,{9}))
        self.assertEqual(set(check.SECOND)-set(f.study.CASES),set())
        with TemporaryDirectory() as work:
            folder = f.Path(work)
            f.write(folder)
            f.write(folder)
            (folder/"z1"/next(iter(files["z1"]))).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                f.write(folder)
        client = f.program()
        self.assertIn(b"argc!=12",client)
        self.assertIn(b"w<clients) counters_for",client)
        self.assertIn(b"streams[w].row",client)

    def test_ownership(self):
        for _,j,method in f.GROUPS[:4]:
            readers = sessions(j)
            routes = check.assignments(readers,list(range(6)),j,"native","test")
            self.assertEqual(routes,[list("UUUU")]*2)
            v = check.sample(workers(j,method),readers,0,1,0,960000,500,j,method)
            self.assertEqual((v["elapsed"],v["client"],v["backend"]),(1,18000*j/960000,.1))
            self.assertAlmostEqual(v["queue"],(j*1200+4*3000)/960000)
            self.assertEqual(v["polls"],0 if method=="blocking" else j/4)
        for key in ("owner","backend","mask"):
            readers = sessions(2)
            if key=="owner":
                readers[3]["pid"] = readers[0]["pid"]
            if key=="backend":
                readers[3]["sessions"][0]["pid"] = 101
            if key=="mask":
                readers[3]["cpus"] = [0,1]
            with self.assertRaises(ValueError):
                check.assignments(readers,list(range(6)),2,"native","test")

    def test_counts(self):
        for i,k,v in ((0,10,241),(1,11,239),(2,3,101),(3,2,970000),(0,0,240),
                      (2,4,3000),(3,6,1),(3,7,0),(0,12,239),(2,12,240)):
            part = workers(2,"poll")
            part[i][k] = v
            with self.assertRaises(ValueError):
                check.sample(part,sessions(2),0,1,0,960000,500,2,"poll")

    def test_pairs(self):
        x = tuple((1-2*(f.study.CASES.index(c)%2))*e*r for e,c,r in stats.CELLS)
        self.assertEqual(stats.disagreement(x),(1,2,3,4,5,6))
        with self.assertRaises(ValueError):
            stats.disagreement(x[:-1])

    def test_cost(self):
        rows = []
        for code,b,m,a,(e,c,r) in product(range(8),f.BUILDS,stats.MIX,"AB",stats.CELLS):
            _,j,method = f.GROUPS[code]
            t = 20+j+(method=="blocking")
            if m=="packed":
                if b=="kpool":
                    t += (1+j*r) if a=="B" else 2
                if b=="native" and a=="A":
                    t -= 2*r
            values = dict.fromkeys(stats.METRICS,0)
            values.update(elapsed=t,queue=2*j)
            rows.append(dict(code=code,build=b,mode=m,arm=a,stage="z"+str(e),
                             case=c,rep=r,**values))
        self.assertEqual(len(rows),13824)
        data = dict(stats.tables(reversed(rows)))
        self.assertEqual({k:len(v) for k,v in data.items()},
                         dict(rates=96,stock=40,savings=32,interactions=32,changes=54,combined=32))
        def find(table,**kwargs):
            item, = (x for x in data[table] if x["cpus"]==6 and x["clients"]==2
                     and all(x[k]==v for k,v in kwargs.items()))
            return item
        r = find("interactions",comparison="choice")
        self.assertEqual((r["d"],r["g"],r["e6"]),(2,2,2))
        self.assertEqual(find("interactions",comparison="same")["d"],-1)
        self.assertEqual(find("interactions",comparison="adjusted")["d"],0)
        r = find("changes",metric="choice")
        self.assertEqual((r["four"],r["here"],r["change_lo"],r["change_hi"]),(4,2,-2,-2))
        self.assertEqual(find("changes",metric="queue")["change"],-4)
        self.assertEqual(find("savings",base="kpool",mode="packed")["saved"],2)
        r = find("combined",build="kfixed",mode="even")
        self.assertEqual((r["base_us"],r["alternative_us"],r["saved"],r["pct"]),(25,22,3,12))
        for bad in (rows[:-1],rows+[deepcopy(rows[0])]):
            with self.assertRaises(ValueError):
                stats.index(bad)


if __name__=="__main__":
    unittest.main()
