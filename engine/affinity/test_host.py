from unittest import TestCase

import check_host as h
import labels


class Affinity(TestCase):
    def timeline(self):
        rows = {k:[] for k in labels.SETTINGS}
        n = 0
        for i,order in enumerate((labels.SETTINGS,*labels.ORDERS)):
            for k in order:
                n += 1
                rows[k].append(dict(setting=k,round=h.w.ROUNDS[i],receipt=str(n),
                                    samples=[dict(utc=f"2026-03-01T04:12:{n:02d}",monotonic_ns=n)]))
        return rows

    def test_order(self):
        rows = self.timeline()
        h.chronology(rows)
        rows["Pin"][2]["samples"][0]["monotonic_ns"] = 100
        self.assertRaisesRegex(ValueError,"boot order",h.chronology,rows)
        rows = self.timeline()
        rows["Pin"][2]["receipt"] = rows["Any"][1]["receipt"]
        self.assertRaisesRegex(ValueError,"twice",h.chronology,rows)

    def test_scatter(self):
        rows = [dict(policy="wide",arm="B",case=c,rep=i,mode=m,build=b,elapsed=10+
                     (2*i-1)*g*(m=="packed"))
                for c in h.w.study.CASES for i in (0,1) for m in ("even","packed")
                for b,g in (("native",1),("kpool",3),("kfixed",1))]
        self.assertEqual(h.scatter(rows,"native","B"),0)
        self.assertEqual(h.scatter(rows,"kpool","B"),4)
        self.assertRaises(ValueError,h.scatter,rows[:-1],"kpool","B")
        self.assertRaises(ValueError,h.scatter,rows+rows[:1],"native","B")

    def test_pairs(self):
        x = tuple(range(6))
        data = {k:dict(gap=tuple(i+j for i in x)) for j,k in enumerate(labels.SETTINGS)}
        rows = {r["setting"]:r for r in h.series(data)}
        self.assertEqual(rows["Any"]["value"],2.5)
        for setting,c in (("Any-Pin",-2),("Set-Pin",-1),("Any-Set",-1)):
            self.assertEqual(rows[setting]["positive"],0)
            for column in ("value","value_lo","value_hi","r2","r6"):
                self.assertEqual(rows[setting][column],c)
