from copy import deepcopy
from unittest import TestCase
import after_restart as r


class AcrossBoots(TestCase):
    def test_orders(self):
        a = dict(utc="2026-12-30T11:52:08+00:00",monotonic_ns=900,kernel=500)
        b = dict(utc="2026-12-30T12:04:49+00:00",monotonic_ns=50,kernel=20)
        r.ordered(a,b,False)
        with self.assertRaisesRegex(ValueError,"boot order"):
            r.ordered(a,b)
        with self.assertRaisesRegex(ValueError,"UTC order"):
            r.ordered(b,a,False)
        for k in ("kernel","monotonic_ns"):
            with self.assertRaisesRegex(ValueError,"host restart"):
                r.ordered(a,dict(b,**{k:a[k]+1}),False)

    def test_interruption(self):
        original = r.read(r.GAP/"stopped.json")
        r.stopped(original)
        for field in ("samples","progress"):
            partial = deepcopy(original)
            partial[field].pop()
            with self.assertRaises(ValueError):
                r.stopped(partial)
        with self.assertRaisesRegex(ValueError,"archive"):
            r.stopped(dict(original,archive_bytes=1))

    def test_last_slot(self):
        runs = {}
        for label in r.SETTINGS:
            rows = []
            for stage in r.c.ROUNDS:
                for u,counts in r.c.COUNTS.items():
                    for n in counts:
                        for z in r.c.STATS:
                            for mix in r.c.MIXES:
                                row = dict(stage=stage,updates=u,entries=n,stats=z,mix=mix)
                                rows.append(dict(row,**dict.fromkeys(r.c.FIELDS,0)))
            runs[label] = rows
        first = [dict(x) for x in runs["poll"] if x["stage"]=="j6"]
        for x in first:
            if x["stats"]=="with" and x["updates"]==715:
                if x["entries"]==129:
                    x["paid_within"] = 8
                if x["entries"]==122:
                    x["paid_live"] = 6
        data = list(r.sensitivity(runs,first))
        self.assertEqual(len(data),90)
        for row in data:
            expected = 0
            if row["setting"]=="poll-first":
                if row["contrast"]=="128-129" and row["basis"]=="paid_within":
                    expected = 2
                if row["contrast"]=="715 at 122" and row["basis"]=="paid_live":
                    expected = -1
            self.assertEqual(row["us"],expected)
            self.assertEqual(row["r6"]=="",row["schedules"]==5)
