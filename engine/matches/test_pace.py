from unittest import TestCase
from pace import one


class End(TestCase):
    def test_tied_last_reply(self):
        a,b = [240,0,960000,600000,0,240],[0,0,480000,240000,100,242]
        sample = [1,3,0,2,1,960000,10000,[0,*a[1:]],b,a,b]
        row = one(sample)
        self.assertEqual((row["last"],row["elapsed"],row["mean_end"],row["gap"]),(1,1,.75,.25))
        self.assertEqual((row["cpu_7"],row["queue_7"],row["cpu_8"]),(2.5,0,1.5))
        early = [*sample[:7],sample[7],b,[240,*b[1:]],b]
        self.assertEqual(one(early)["last"],0)
        with self.assertRaisesRegex(ValueError,"key 7"):
            one([*sample[:3],1,*sample[4:]])
        with self.assertRaises(ValueError):
            one(sample[:-1])
