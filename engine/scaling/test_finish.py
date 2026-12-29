from copy import deepcopy
import unittest

import finish


def workers(h):
    return [[240*int(i==h),2,8 if i==0 else 6] for i in range(4)]


def blocks(old):
    items = []
    for j in range(8):
        for i in range(4 if old else 2):
            p = j//2
            arm = j%2
            if old:
                items.append([(i+j)%4,arm,i,10,*workers(p)])
            else:
                h = (p+1)%4
                items.append([i,arm,p,h,0,10,1,*workers(h)])
    return items


class FinishTest(unittest.TestCase):
    def test_components(self):
        self.assertEqual(finish.clocks(10,workers(0),0),(10,8,0,2,2,18))
        self.assertEqual(finish.clocks(10,workers(1),1),(10,6,2,2,2,20))
        tie = workers(2)
        tie[2][2] = 8
        self.assertEqual(finish.clocks(10,tie,2),(10,8,0,2,2,20))
        for bad in (workers(1),workers(0)[1:],[[240,0,11],*workers(0)[1:]]):
            with self.assertRaises(ValueError):
                finish.clocks(10,bad,0)

    def test_headers(self):
        for old in (True,False):
            good = blocks(old)
            self.assertEqual(list(finish.packed(good,old)),[((40,26,6,8,8,78),1)]*2)
            altered = deepcopy(good)
            changed = 2 if old else 1
            if old:
                altered[changed][2] = 0
            else:
                altered[changed][3] = 0
            for bad in (altered,good[:-1],good[:changed]+[good[0]]+good[changed+1:]):
                with self.assertRaises(ValueError):
                    list(finish.packed(bad,old))

    def test_center(self):
        rows = [(4,1),(3,2),(1,9),(2,8),(5,3),(6,7)]
        self.assertEqual(finish.middle(rows),[3.5,1.5])
        self.assertEqual(finish.difference((4,1),(3,2)),(1,-1))
        with self.assertRaises(ValueError):
            finish.difference((1,2),(1,))
        with self.assertRaisesRegex(ValueError,"coverage"):
            list(finish.summarize({},set(range(12)),True,"repeat","earlier",{}))
