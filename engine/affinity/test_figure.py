from unittest import TestCase
from xml.etree import ElementTree

import figure as f


class Chart(TestCase):
    def setUp(self):
        self.rows = []
        for i,(key,_,_) in enumerate(f.PANELS):
            for j,setting in enumerate(f.SETTINGS):
                obs = {f"r{n}":n-2+i+j for n in range(1,7)}
                self.rows.append(dict(metric=key,setting=setting,value=1.5+i+j,**obs))

    def test_graph(self):
        pic = f.plot(f.read(self.rows))
        self.assertEqual(ElementTree.fromstring(pic).get("role"),"img")
        self.assertEqual(pic.count(b"<polyline "),12)
        self.assertEqual(pic.count(b'class="symbol '),6)
        self.assertEqual(pic.count(b'class="mark"'),36)

    def test_incomplete(self):
        for changed in (self.rows[:-1],self.rows+self.rows[:1],
                        self.rows[:-1]+[dict(self.rows[-1],value=1234)],
                        self.rows[:-1]+[dict(self.rows[-1],r6="nan")]):
            with self.assertRaises(ValueError):
                f.read(changed)
