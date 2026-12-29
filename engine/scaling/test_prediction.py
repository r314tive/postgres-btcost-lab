from itertools import product
import unittest

import study
import predict
import score


class PredictionTest(unittest.TestCase):
    def test_longest_queue(self):
        for n in study.COUNTS:
            calls = 960//n
            packed = study.counts(n,calls,1,0)
            for a,b in [(4,8),(8,4),(2,2)]:
                even,last = predict.finish(n,a,b)
                self.assertEqual(even,(240*a+720*b)/960/n)
                self.assertEqual(last,max(x*a+(calls-x)*b for x in packed)/960)
                self.assertGreaterEqual(last,even)

    def test_score(self):
        # The difference changes sign between orders. Take the absolute
        # value only after averaging the two orders inside each history.
        def rows():
            for profile,policy,n in score.TEST:
                for c,k,r,b,m in product(study.CASES,"456",range(2),score.BUILDS,study.MODES[:2]):
                    value = 5
                    if b=="kpool" and m=="packed":
                        value += -2 if r else 4
                    yield dict(stage=("w" if profile=="width" else "p")+k,
                               policy=policy,n=n,rep=r,case=c,arm="B",elapsed=value,
                               build=b,mode=m)
        data = list(rows())
        result = dict(score.tables(data))
        self.assertEqual(len(result["accuracy"]),8)
        self.assertEqual(len(result["observed"]),96)
        self.assertTrue(all(x["zero_error"]==1 for x in result["observed"]))
        with self.assertRaises(ValueError):
            dict(score.tables(data[:-1]))
        with self.assertRaises(ValueError):
            dict(score.tables(data+data[:1]))


if __name__=="__main__":
    unittest.main()
