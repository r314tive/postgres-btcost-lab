from itertools import product
import unittest

import masks as f
import check_masks as check


class MaskTest(unittest.TestCase):
    def test_schedule(self):
        files = f.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in f.STAGES.items()}
        self.assertEqual(jobs.pop("mcheck"),6)
        self.assertEqual(sum(jobs.values())*192*960,79626240)
        cpus = [1,3,7,9,10,12]
        for e,r in product(range(6),range(12)):
            self.assertCountEqual(f.order(e,r),range(12))
            for i,pol in enumerate(f.POLICIES):
                n = f.readers(i)
                shift = (e+r)%6
                self.assertEqual(n,int(pol[-1]))
                for w,b in product(range(n),range(2)):
                    expected = [cpu for k,cpu in enumerate(cpus) if (k-shift)%6<2*(1+i//4)]
                    self.assertEqual(f.allowed(cpus,pol,e,r,w,b),expected)
        src = f.program()
        self.assertIn(b"k<2*(1+policy/4)",src)
        self.assertIn(b"argc!=16",src)

    def test_grid(self):
        def rows():
            for e,p,b,m,a,c,r in product(range(1,7),f.POLICIES,f.BUILDS,
                                         ("even","packed"),"AB",f.study.CASES,(0,1)):
                n = int(p[-1])
                time = 10+(b=="kpool" and m=="packed" and a=="B")*(1+2*r)
                wait = 4 if 2*n>int(p[0]) else 1
                yield dict(policy=p,n=n,build=b,mode=m,arm=a,stage="m"+str(e),case=c,rep=r,
                           elapsed=time,early=time,later=time,client=4,backend=5,
                           client_wait=wait,backend_wait=0,early_queue=wait,later_queue=wait,
                           gap=0,monitor=0,migrations=0,together_before=0,together_after=0)
        data = list(rows())
        result = dict(check.tables(data))
        self.assertEqual(len(result["stock"]),144)
        self.assertEqual([x["change"] for x in result["boundaries"]],[3]*3)
        for x in result["interactions"]:
            self.assertEqual(x["d"],2 if x["arm"]=="B" else 0)
            self.assertEqual(x["mean_absolute"],x["d"])
        with self.assertRaises(ValueError):
            check.index(data[:-1])


if __name__=="__main__":
    unittest.main()
