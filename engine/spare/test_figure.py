from unittest import TestCase
from xml.etree import ElementTree

import figure as f


class Plot(TestCase):
    def setUp(self):
        self.rows = []
        for boot in f.BOOTS:
            for _,left,right in f.PANELS:
                for p in f.POSITIONS:
                    for side,time in ((left,10),(right,14)):
                        self.rows.append(dict(layout=side,stage=boot,position=p,
                                              mode="even",native=time,blocks=24))

    def test_points(self):
        pic = f.plot(f.read(self.rows))
        root = ElementTree.fromstring(pic)
        self.assertEqual(root.get("role"),"img")
        self.assertEqual(pic.count(b"+4.00"),8)
        self.assertEqual(pic.count(b'opacity=".44"'),128)

    def test_incomplete(self):
        for changed in (self.rows[:-1],self.rows+self.rows[:1],
                        self.rows[:-1]+[dict(self.rows[-1],native="nan")]):
            with self.assertRaises(ValueError):
                f.read(changed)
