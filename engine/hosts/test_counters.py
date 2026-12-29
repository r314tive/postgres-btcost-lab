from unittest import TestCase

from check_counters import counters


class Scheduler(TestCase):
    def test_outer_span(self):
        for placement,j in ((True,4),(True,7),(False,3)):
            worker = [0]*16 if placement else [0]*6
            if placement:
                worker[4] = worker[7] = 50
            block = [0]*5+[100,10,worker]
            worker[j:j+2] = [100,10]
            self.assertEqual(len(list(counters(block,placement))),2 if placement else 1)
            for x,y,why in ((101,0,"CPU exceeds"),(99,12,"outer span")):
                worker[j:j+2] = [x,y]
                with self.assertRaisesRegex(ValueError,why):
                    list(counters(block,placement))
