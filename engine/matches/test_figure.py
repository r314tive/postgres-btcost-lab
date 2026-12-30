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

    def test_layout(self):
        rows = []
        for u in f.UPDATES:
            for n,order in f.entries(u,False,True):
                for i,s in enumerate(f.SETTINGS):
                    x = (n-100)/40+i+int(order=="close")
                    rows.append(dict(updates=str(u),entries=str(n),setting=s,
                                     measure="within",mix="packed",contrast=order,
                                     us=x,us_lo=x-.3,us_hi=x+.3,
                                     **{f"r{j}":x for j in range(1,7)}))
        extra = [dict(rows[0],contrast="close-spread"),dict(rows[0],entries="64-112")]
        data = f.data(rows+extra,False,True)
        pic = f.plot(data,False,True)
        self.assertEqual(len(data),16)
        self.assertEqual(ElementTree.fromstring(pic).get("role"),"img")
        self.assertEqual(pic.count(b'class="bar '),16)
        self.assertIn(b"64 matches on Close",pic)
        self.assertIn(b"112 matches on Spread",pic)
        for last in (dict(rows[-1],contrast="spread"),dict(rows[-1],entries="64-112"),
                     dict(rows[-1],r4="nan"),dict(rows[-1],us="3")):
            with self.assertRaises(ValueError):
                f.data(rows[:-1]+[last],False,True)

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
