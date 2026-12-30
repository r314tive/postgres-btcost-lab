from unittest import TestCase
from xml.etree import ElementTree

import figure as f


class Plot(TestCase):
    def sample(self,limit):
        rows = []
        for u in f.UPDATES:
            for n in f.entries(u,limit):
                for i,s in enumerate(f.SETTINGS):
                    x = (n-125)/8 if limit else n/25-1
                    x += i
                    obs = {f"r{j}":x for j in range(1,7)}
                    rows.append(dict(updates=u,entries=n,setting=s,measure="within",mix="packed",
                                     contrast="with-without" if limit else str(n),
                                     us=x,us_lo=x-.3,us_hi=x+.3,**obs))
        return rows

    def test_graph(self):
        for limit in (False,True):
            rows = self.sample(limit)
            pic = f.plot(f.data(rows,limit),limit)
            self.assertEqual(ElementTree.fromstring(pic).get("role"),"img")
            self.assertEqual(pic.count(b'class="bar '),16 if limit else 12)
            for changed in (rows[:-1],rows+rows[:1],rows[:-1]+[dict(rows[-1],us="nan")],
                            rows[:-1]+[dict(rows[-1],us_hi="-12")]):
                with self.assertRaises(ValueError):
                    f.data(changed,limit)
