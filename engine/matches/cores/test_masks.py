from collections import Counter
import unittest

import core_masks as m


class Masks(unittest.TestCase):
    def test_equal_use(self):
        for setting in m.SETTINGS:
            total = Counter()
            for s in m.SCHEDULES[1:]:
                v = m.numbers(setting,s)
                self.assertEqual(len(set(v)),6)
                counts = Counter(i//2 for i in v)
                self.assertEqual(len(counts),int(setting[1]))
                self.assertEqual(set(counts.values()),{6//int(setting[1])})
                self.assertEqual(v,m.numbers("P"+setting[1],s))
                total.update(v)
            self.assertEqual(total,Counter({i:3 for i in range(20,32)}))
        self.assertEqual(m.numbers("P6","1"),[20,22,24,26,28,30])
        self.assertEqual(m.numbers("D3","1"),[21,22,24,25,23,20])

    def test_order(self):
        self.assertEqual(len(set(m.order())),28)
        for group in m.ORDERS:
            self.assertEqual(set(group),set(m.SETTINGS))
            self.assertEqual(group[0][0],group[1][0])
        for a,b in (("D6","D3"),("P6","P3"),("D6","P6"),("D3","P3")):
            self.assertEqual(sum(r.index(a)<r.index(b) for r in m.ORDERS),3)
        for args in (("D","check"),("P6","7"),("P3",1)):
            with self.assertRaises(ValueError):
                m.numbers(*args)

    def test_records(self):
        points = [dict(phase=k,at_ns=i*1000000,threads_100ns=[i*9000]*6,
                       masks=m.masks("P3","3") if i else [m.ALL]*6) for i,k in enumerate(m.PHASES)]
        self.assertTrue(m.check_points(points,"P3","3"))
        with self.assertRaisesRegex(ValueError,"mask"):
            m.check_points(points,"P6","3")
        with self.assertRaisesRegex(ValueError,"samples"):
            m.check_points(points[:-1],"P3","3")
        points[4]["threads_100ns"][3] = points[3]["threads_100ns"][3]
        with self.assertRaisesRegex(ValueError,"inactive"):
            m.check_points(points,"P3","3")
