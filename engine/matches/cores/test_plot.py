from unittest import TestCase
from xml.etree import ElementTree as ET
import plot_cores as c


class Figure(TestCase):
    def setUp(self):
        self.rows = []
        for k,op,unit in c.PANELS:
            for tag in "DP":
                seq = (-1,1,2,-2,3,0) if unit=="percent" else (0,)*6
                self.rows.append(dict(mix="packed",measure=k,contrast=tag+"_"+op,unit=unit,
                                      positive=sum(x>0 for x in seq),value=sum(seq)/6,
                                      **{f"r{i}":v for i,v in enumerate(seq,1)}))

    def test_six_schedules(self):
        root = ET.fromstring(c.plot(self.rows))
        self.assertEqual(len(root.findall(".//{*}circle")),13)
        self.assertEqual(len(root.findall(".//{*}path[@class='right']")),13)
        self.assertIn("6. Default +0.000, poll +0.000",root.find("{*}desc").text)

    def test_wrong_input(self):
        for other in (self.rows[:-1],self.rows*2):
            self.assertRaises(ValueError,c.plot,other)
        for override in (dict(positive=2),dict(value=1),dict(unit="us"),dict(r2="nan")):
            self.assertRaises(ValueError,c.plot,[self.rows[0]|override,*self.rows[1:]])
