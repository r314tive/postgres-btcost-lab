from unittest import TestCase
from math import inf, nan

import references as r


class Reference(TestCase):
    def test_shift(self):
        x = r.reprice(21,22,18,24)
        self.assertEqual((x["stock_flip"],x["pool_flip"]),(1,0))
        self.assertEqual((x["within"],x["stock"],x["rule"]),(1,-3,3))
        self.assertEqual((x["stock_shift"],x["pool_shift"]),(-4,2))
        x = r.reprice(21,19,18,24)
        self.assertEqual((x["stock_flip"],x["pool_flip"]),(0,1))
        self.assertEqual(x["within"]+x["pool_shift"],x["rule"])
        self.assertEqual(x["within"]+x["stock_shift"],x["stock"])

    def test_ties_and_bad_clocks(self):
        for x in (r.reprice(4,4,3,5),r.reprice(4,5,4,4)):
            self.assertEqual((x["stock_flip"],x["pool_flip"]),(0,0))
        for t in (0,-1,nan,inf):
            self.assertRaisesRegex(ValueError,"clocks",r.reprice,1,1,t,1)

    def test_change_of_baseline(self):
        rows = [dict(policy=p,case=c,rep=i,mode=m,build=b,arm=a,
                     elapsed=20+(m=="packed")*i*((p=="wide")+1)*(
                         3*(b=="native")+2*(b=="kpool")+(a=="B" and b=="kfixed")))
                for p in ("three","wide") for c in r.CASES for i in r.ORDERS
                for m in r.MIXES for b in r.w.BUILDS for a in "AB"]
        values = r.disagreement(rows)
        for k,d in (("stock_A",3),("stock_B",2),("pool_A",2),("pool_B",1),("within",1)):
            self.assertEqual(values["three_"+k],d)
            self.assertEqual(values["wide_"+k],2*d)
            self.assertEqual(values["increase_"+k],d)
        self.assertRaises(ValueError,r.disagreement,rows[:-1])
        self.assertRaises(ValueError,r.disagreement,rows+rows[:1])
