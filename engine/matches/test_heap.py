from hashlib import sha256
from itertools import product
from unittest import TestCase
from copy import deepcopy
import re

import check_heap as h
import heap_order as g


def observed(n,close):
    order = g.seats() if close else {}
    def row(i):
        slot = order.get(i,i)-1
        return [i,f"({slot//70},{slot%70+1})"]
    codes = [7]+[i for i in range(12,2000) if ((i-12)*719)%1988<n-1]
    physical = [0]*12000
    for i in range(1,12001):
        physical[order.get(i,i)-1] = str(i)
    physical.remove("9")
    return dict(order_sha=sha256(",".join(physical).encode()).hexdigest(),
                rows=12000,distinct=12000,correct=12000,writing=True,freq=n/12000,
                matches=[row(i) for i in codes],cold=[row(8)])


class Layout(TestCase):
    def test_move(self):
        seats = g.seats()
        self.assertEqual(len(seats),216)
        self.assertEqual(set(seats),set(seats.values()))
        self.assertTrue(all(12<=i<2000 for i in seats))
        for n in (32,64,84,112):
            self.assertEqual([seats.get(i,i) for i in g.candidates(n)],list(range(12,n+11)))
            a,b = (observed(n,flag) for flag in (True,False))
            self.assertEqual([row[0] for row in a["matches"]],[row[0] for row in b["matches"]])
            self.assertEqual(g.count_pages(a,n,"close")["pages"],1 if n==32 else 2)
            self.assertEqual(g.count_pages(b,n,"spread")["pages"],22 if n==32 else 29)

    def test_wrong_table(self):
        data = observed(64,False)
        for key,value in (("freq",65/12000),("writing",False),("correct",11999),("distinct",11998)):
            self.assertRaises(ValueError,g.count_pages,data|{key:value},64,"spread")
        for i,v in ((0,8),(1,"(0,7)"),(1,"(0,-1)")):
            damaged = deepcopy(data)
            damaged["matches"][2][i] = v
            self.assertRaises(ValueError,g.count_pages,damaged,64,"spread")

    def test_mislabeled_order(self):
        for layout in ("close","spread"):
            sample = observed(32,layout!="close")
            with self.assertRaisesRegex(ValueError,"heap order"):
                g.count_pages(sample,32,layout)
        self.assertRaises(ValueError,g.order_digest,"unknown")

    def test_only_order_changes(self):
        count = 0
        for stage in g.STAGES:
            files = g.inputs(stage)[stage]
            count += len(files)
            for name,body in files.items():
                if "close-" in name:
                    spread = files[name.replace("close-","spread-")]
                    copy = re.sub(rb"ORDER BY CASE i .*? ELSE i END;",b"ORDER BY g.i;",body)
                    self.assertIn(b"AS g(i) ORDER BY g.i;",spread)
                    self.assertNotIn(b"ORDER BY i;",spread)
                    self.assertEqual(copy,spread)
                    self.assertEqual(body.count(b" WHEN ")-spread.count(b" WHEN "),216)
                    self.assertLess(body.index(b"STEP rotate"),body.index(b"STEP layout"))
                    self.assertLess(body.index(b"STEP layout"),body.index(b"dblink_disconnect"))
        self.assertEqual(count,52)
        self.assertRaises(ValueError,g.inputs,"x1")

    def test_signs(self):
        def series(scale):
            for key in product(h.ROUNDS,h.UPDATES,h.COUNTS,h.LAYOUTS,h.MIXES):
                stage,u,n,s,t = key
                x = (scale if s=="close" else 0)-(n-64)/48
                yield dict(stage=stage,updates=u,entries=n,layout=s,mix=t,**dict.fromkeys(h.FIELDS,x))
        sample = list(series(1.5))
        v = dict(h.effects(sample))
        self.assertEqual(v[473,"packed","within",112,"close-spread"],(1.5,)*6)
        self.assertEqual(v[715,"even","live","64-112","spread"],(1,)*6)
        self.assertEqual(v[473,"packed","within","64-112","close-spread"],(0,)*6)
        self.assertRaises(ValueError,dict,h.effects(sample[:-1]))
        self.assertRaises(ValueError,dict,h.effects(sample+sample[:1]))
        rows = list(h.series({"default":sample,"poll":list(series(2))}))
        self.assertEqual(len(rows),2592)
        r = next(r for r in rows if r["setting"]=="default-poll" and r["entries"]==64
                 and r["contrast"]=="close-spread")
        self.assertEqual((r["us"],r["us_lo"],r["us_hi"],r["positive"]),(-.5,-.5,-.5,0))
