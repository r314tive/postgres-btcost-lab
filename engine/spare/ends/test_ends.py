from collections import Counter
from itertools import permutations
from unittest import TestCase
import json

import ends as e


def example():
    probe = e.HERE.parent.parent/"roundtrip/example16.json"
    rec = json.loads(probe.read_bytes())[0]["rows"][0]
    result = dict(source=e.digest(e.Path(e.__file__)),reader=e.READER,
                  cpus=[1,3,5,7],observations=[])
    for d,(s,c) in enumerate(((1,3),(3,1))):
        rows = []
        for label in e.matrix(d):
            jobs = [dict(cpu=k,observed=[[k,5],[k,5]],exit=-15,cpu_us=10000) for k in e.masks(label,s,c,5,7)]
            rows.append(dict(name=label,client=s if label=="Same" else c,loops=jobs,
                             window_ns=rec["wall_ns"]+2000000,**{k:rec[k] for k in ("wall_ns","report")}))
        result["observations"].append(dict(server=s,rows=rows))
    return result


class Endpoints(TestCase):
    def setUp(self):
        self.p = e.reader()

    def test_schedule(self):
        self.assertEqual(e.matrix(1),e.matrix(0)[::-1])
        for reverse in (0,1):
            order = e.matrix(reverse)
            rows = [order[i:i+6] for i in range(0,36,6)]
            for row in rows+list(zip(*rows)):
                self.assertEqual(Counter(row),Counter(e.LABELS))
            pairs = [x for row in rows for x in zip(row,row[1:])]
            self.assertEqual(Counter(pairs),Counter(permutations(e.LABELS,2)))

    def test_positions(self):
        sets = [e.masks(k,4,0,1,7) for k in e.LABELS]
        self.assertEqual(sets,[[],[],[1,7],[0,7],[1,4],[0,4]])
        rows = e.check(example(),self.p)
        self.assertEqual(sum(r["jobs"] for r in rows),96)
        self.assertEqual(e.summary(rows,"tps_us")["interaction"],0)
        self.assertEqual(e.summary(rows,"cpu_us")["Both"],2)
        for r in rows:
            self.assertLessEqual(r["min_us"],r["cpu_us"])
            self.assertGreaterEqual(r["max_us"],r["min_us"])

    def test_missing(self):
        data = example()
        data["observations"][1]["rows"].pop()
        self.assertRaisesRegex(ValueError,"count",e.check,data,self.p)

    def test_jobs(self):
        for k,v,reason in (("cpu",7,"loop CPUs"),("exit",-14,"exit or time"),
                           ("observed",[[3,5],[3,0]],"observed"),("cpu_us",10**12,"time")):
            data = example()
            data["observations"][0]["rows"][2]["loops"][0][k] = v
            self.assertRaisesRegex(ValueError,reason,e.check,data,self.p)

    def test_client(self):
        bad = example()
        bad["observations"][0]["rows"][1]["client"] = 1
        self.assertRaisesRegex(ValueError,"arrangement",e.check,bad,self.p)
        bad = example()
        bad["observations"][0]["rows"][0]["report"] = ""
        self.assertRaises(ValueError,e.check,bad,self.p)
