from itertools import product
from unittest import TestCase

import refresh as r


def fixture(labels=("local",)):
    fees = {"with":11000,"without":8000}
    prices,plans = [],[]
    for s,u,z in product(labels,r.COUNTS,fees):
        for build in r.BUILDS:
            n = {473:127,715:130}[u]
            plans.append(dict(setting=s,updates=u,entries=n,stats=z,stage="jcheck",build=build,rep="0"))
        for t,n in product(r.STAGES,r.COUNTS[u]):
            base = dict(setting=s,updates=u,entries=n,stats=z,stage=t)
            fee = fees[z]
            for build,i in product(r.BUILDS,("0","1")):
                plans.append(dict(base,build=build,rep=i,analyze_us=fee,path="U",live7=32,open7=1))
            for mix in r.MIXES:
                live = 18 if z=="with" else 19
                prices.append(dict(base,mix=mix,original=20,native=21,live=live,gross=3,cost=1,
                                   net=2,within=20-live,against_stock=21-live,analyze=fee/100000,
                                   paid_live=live+fee/100000,paid_within=20-live-fee/100000))
    return prices,plans


class Refresh(TestCase):
    def test_lists(self):
        for labels in (("local",),("default","poll")):
            table = r.prepare(*fixture(labels))
            for idle in labels:
                cell = table[idle][715][122]
                self.assertEqual(len(cell["with"]),6)
                a,b = (cell[z][0] for z in ("without","with"))
                self.assertEqual(b["fee"]-a["fee"],3000)
                self.assertEqual(a["packed"]["live"]-b["packed"]["live"],1)

    def test_incomplete(self):
        prices,plans = fixture()
        for bad in (plans[1:],plans[:-1],plans+plans[:1]):
            with self.assertRaises(ValueError):
                r.prepare(prices,bad)
        for bad in (prices[:-1],prices+prices[:1]):
            with self.assertRaises(ValueError):
                r.prepare(bad,plans)
        for field,value in (("net",3),("within",-1),("analyze",8000),("live","nan")):
            with self.assertRaises(ValueError):
                r.prepare([dict(prices[0],**{field:value}),*prices[1:]],plans)
