from collections import Counter
from copy import deepcopy
from itertools import permutations
from unittest import TestCase

import loads as j
import check_jobs as c


def pair():
    def job(pid,cpu):
        return dict(pid=pid,cpu=cpu,policy=5,total_us=35,cpu_ns=[4000,8000,2000,3000])
    return dict(position=2,window_ns=70000,brackets_ns=[11000]*4,jobs=[job(25,2),job(26,3)])


def check(test):
    blocks = [[0]*5+[10000] for i in range(4)]
    j.check_pair(test,blocks,2,[2,3,4,5,0,1],{24})


class Jobs(TestCase):
    def test_positions(self):
        for row in j.SQUARE:
            self.assertEqual(sorted(row),list(range(4)))
        for col in zip(*j.SQUARE):
            self.assertEqual(sorted(col),list(range(4)))
        pairs = Counter(t for row in j.SQUARE for t in zip(row,row[1:]))
        self.assertEqual(pairs,Counter(permutations(range(4),2)))
        self.assertEqual(j.MASKS,((),(4,5),(0,1),(2,3)))
        self.assertEqual(j.POLICIES[2:7],j.PINNED)

    def test_operating_times(self):
        check(pair())
        for field,bad in (("cpu",3),("pid",24),("pid",26),("total_us",14),
                          ("total_us",80),("cpu_ns",[5000]*3),("cpu_ns",[18000,0,0,0]),
                          ("policy",0)):
            rec = pair()
            rec["jobs"][0][field] = bad
            with self.assertRaises(ValueError):
                check(rec)
        for field,bad in (("position",3),("jobs",[]),("brackets_ns",[20]*4),("window_ns",1000)):
            rec = pair()
            rec[field] = bad
            with self.assertRaises(ValueError):
                check(rec)

    def test_clocks(self):
        original,changed = j.w.program(),j.program()
        timed = b"        b->start=ns();\n        notify_all('G',b->first);\n        wait_all('D');\n        b->finish=ns();"
        for code in (original,changed):
            self.assertEqual(code.count(timed),1)
        self.assertLess(changed.index(b"sample_jobs(g,j%4,0);"),changed.index(timed))
        self.assertLess(changed.index(timed),changed.index(b"sample_jobs(g,j%4,1);"))

    def test_known_answers(self):
        fake = []
        for pos,x,y in zip(j.POSITIONS,(98,100,10,99),(11,12,17,5)):
            for layout,t in zip(j.PINNED,(5,25,y,6,x)):
                fake.append(dict(position=pos,layout=layout,native=t,mode="even"))
        result = c.outcomes(fake)
        self.assertEqual([result[k] for k in ("first","second","symmetric","unused")],[90,12,0,1])
        with self.assertRaises(ValueError):
            c.outcomes(fake[:-1])

    def test_assignment(self):
        items = []
        for stage in ("j1","j2","j3","j4"):
            row = []
            for rank,case in enumerate(j.cases(stage)):
                square = j.SQUARE[(rank+j.ORIGINAL[stage][1])%4]
                for rep in (0,1):
                    for build in j.BUILDS:
                        for layout in j.POLICIES:
                            n = j.readers(j.POLICIES.index(layout))
                            for m,a,pair,hot,first in j.w.study.design(1,j.epoch(stage),rank,n):
                                pos = j.POSITIONS[square[pair]] if layout in j.PINNED else "off"
                                row.append(dict(case=case,stage=stage,rep=rep,build=build,layout=layout,
                                                pair=pair,hot=hot,position=pos,arm="AB"[a],wall_ns=960000,
                                                loop_ns=0,mode=("even","packed")[m],ab=1,cd=1,cd_last=.5))
            cells = list(c.cells(row))
            self.assertEqual(len(cells),40)
            self.assertTrue(all(g["blocks"]==24 and g["vs_native"]==0 for g in cells))
            items.extend(row)
        c.balance(items)
        target = next(i for i,r in enumerate(items) if r["layout"]=="half")
        bad = deepcopy(items[target])
        bad["pair"] = (bad["pair"]+1)%4
        items[target] = bad
        with self.assertRaisesRegex(ValueError,"pair balance"):
            c.balance(items)
