from collections import Counter
from copy import deepcopy
from unittest.mock import patch
import unittest

import check_threads as check
import threads as bench


def result(mask,e,wb):
    rows = []
    for j,t in bench.order(e,len(mask),wb):
        body = f"""transaction type: -
query mode: prepared
number of clients: 4
number of threads: {j}
number of transactions per client: {t}
number of transactions actually processed: {4*t}/{4*t}
number of failed transactions: 0 (0.000%)
tps = 100000.000000 (without initial connection time)
"""
        rows.append(dict(threads=j,calls=t,report=body,wall_ns=12000*4*t))
    return dict(cpus=mask,rows=rows)


class ThreadTest(unittest.TestCase):
    def test_schedule(self):
        cpus = [1,2,4,5,8,11]
        jobs = list(check.jobs(cpus,False))
        self.assertEqual(list(check.jobs(cpus,True)),[(6,cpus[:4],x) for x in (True,False)])
        self.assertEqual(len(jobs)*8,192)
        used,first = Counter(),Counter()
        calls = 0
        for i,(e,mask,wb) in enumerate(jobs):
            self.assertEqual(i//4,e)
            if i%2==0:
                first[len(mask),wb] += 1
                self.assertEqual(jobs[i+1],(e,mask,not wb))
                if len(mask)==4:
                    used.update(mask)
            self.assertEqual(len(mask),6 if (e+i//2)%2==0 else 4)
            seq = bench.order(e,len(mask),wb)
            self.assertEqual(seq,seq[::-1])
            self.assertCountEqual(seq[:4],[(2,240),(4,240),(2,10000),(4,10000)])
            calls += sum(4*t for _,t in seq)
        self.assertEqual(calls,3932160)
        self.assertEqual(used,Counter({cpu:4 for cpu in cpus}))
        self.assertEqual(first,Counter({(n,wb):3 for n in (4,6) for wb in (False,True)}))
        sql = check.sql(0)
        self.assertEqual(sql.count(b"STEP threads"),1)
        self.assertEqual(sql.count(b'conf/threads.py" --inside 0'),1)
        self.assertNotIn(b"STEP scale",sql)

    def test_report(self):
        mask = [0,1,2,4]
        original = result(mask,0,False)
        def rates(data):
            return bench.rates(data,mask,0,False)
        self.assertEqual(set(rates(original).values()),{(10,12)})
        for bad in (dict(original,cpus=mask[::-1]),dict(original,rows=original["rows"][1:]),
                    dict(original,rows=original["rows"][1:]+original["rows"][:1])):
            with self.assertRaises(ValueError):
                rates(bad)
        body = original["rows"][0]["report"]
        for bad in (body+body,body+"number of clients: 1\n",body.replace("threads: 2","threads: 1"),
                    body.replace("prepared","simple"),body.replace("40000/","39999/"),
                    body.replace("failed transactions: 0","failed transactions: 1"),
                    body.replace("100000.","0.")):
            data = deepcopy(original)
            data["rows"][0]["report"] = bad
            with self.assertRaises(ValueError):
                rates(data)
        for ns in (0,-1,1,0.5):
            data = deepcopy(original)
            data["rows"][2]["wall_ns"] = ns
            with self.assertRaises(ValueError):
                rates(data)

    def test_restore(self):
        current = {2,4,6,8,10,12}
        def put(pid,mask):
            self.assertEqual(pid,0)
            current.clear()
            current.update(mask)
        def read(pid):
            return current.copy()
        def bad():
            self.assertEqual(current,{2,4})
            raise OSError("failed")
        with patch.object(bench.os,"sched_getaffinity",read,create=True), \
             patch.object(bench.os,"sched_setaffinity",put,create=True):
            original = current.copy()
            with self.assertRaises(OSError):
                bench.pinned([2,4],bad)
            self.assertEqual(current,original)
            self.assertEqual(bench.pinned([2,6],read,0),{2,6})
            self.assertEqual(current,original)

    def test_difference(self):
        data = {}
        for e,mask,wb in check.jobs(list(range(6)),False):
            n = len(mask)
            data[e,n,"wb" if wb else "empty"] = {
                (j,t):(n if j==4 else 5,10+j) for j,t in bench.TESTS}
        rows = list(check.compare(data))
        self.assertEqual(len(rows),24)
        self.assertEqual([r["extra"] for r in rows[:6]],[-1,1,2,-2,-2,0])
        for r in rows:
            self.assertEqual(r["extra_lo"],r["extra_hi"])
