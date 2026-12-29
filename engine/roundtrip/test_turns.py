from collections import Counter
from itertools import product, permutations
import unittest

import turns as f
import make_turns
import check_turns as check
import turn_stats as stats


class TestTurns(unittest.TestCase):
    def test_schedule(self):
        files = f.frozen()
        jobs = {k:len(files[k])*r*len(b) for k,(_,r,b) in f.STAGES.items()}
        self.assertEqual(jobs.pop("vcheck"),6)
        self.assertEqual(sum(jobs.values())*288*960,119439360)
        for e,r in product(range(6),range(12)):
            self.assertCountEqual(f.order(e,r),range(9))
            for policy,n in f.GROUPS:
                self.assertEqual((960//n)%8,0)
                design = list(f.design(e,r,n))
                self.assertEqual(len(design),32)
                self.assertEqual(Counter((m,a) for m,a,*_ in design),
                                 {k:4 for k in product((0,1),range(4))})
                for mode in range(2):
                    sets = [[a for m,a,p,*_ in design if p==i and m==mode] for i in range(4)]
                    for position in zip(*sets):
                        self.assertCountEqual(position,range(4))
                    self.assertCountEqual([p for seq in sets for p in zip(seq,seq[1:])],
                                          permutations(range(4),2))

    def test_pipeline(self):
        src = make_turns.program()
        self.assertEqual(src.count(b"PQsendPipelineSync(db)"),1)
        self.assertIn(b"PGRES_PIPELINE_SYNC",src)
        self.assertIn(b"SELECT 1 AS tenant",src)
        self.assertIn(b"SELECT * FROM acct WHERE code=$1 AND ver=$2",src)
        self.assertNotIn(b"bindrow(b->arm",src)

    def test_migrations_surround_locations(self):
        src = make_turns.program()
        self.assertIn(b"if (!after) now[3]=migrations(pid);",src)
        self.assertIn(b"if (after) now[3]=migrations(pid);",src)
        self.assertLess(src.index(b"if (!after) now[3]"),src.index(b"=last_cpu(pid)"))
        self.assertLess(src.index(b"=last_cpu(pid)"),src.index(b"if (after) now[3]"))
        self.assertNotEqual(src,make_turns.program(first=True))

    def test_bad_location(self):
        w = [0,2,9000,7,10,6,4,50,5,4,0,0,1,1,0,1,960]
        reader = dict(sessions=[dict(pid=7)],cpus=[0,1],backend_cpus=[1])
        args = ([w],[reader],0,9100,70,960,0)
        with self.assertRaisesRegex(ValueError,"CPU changed without migration"):
            check.sample(*args)
        w[10] = 1
        self.assertEqual(check.sample(*args)["migrations"],1/960)

    def test_sync(self):
        w = [240,2,9000,7,10,6,4,50,5,4,0,0,2,2,2,2,960]
        reader = dict(sessions=[dict(pid=7)],cpus=[2],backend_cpus=[2])
        args = ([w],[reader],0,9100,70,960,0)
        row = check.sample(*args)
        self.assertEqual(row["slices"],8/960)
        self.assertEqual(row["stable_together"],1)
        w[-1] -= 1
        with self.assertRaises(ValueError):
            check.sample(*args)

    def test_arithmetic(self):
        series = [e+(1-2*r) for e,c,r in stats.CELLS]
        self.assertEqual(stats.by_epoch(series),tuple(range(6)))
        self.assertEqual(stats.by_order(series),2)
        change = stats.changes([5,4,7,1,1,6],[-1,0,3,-3,-3,2])
        self.assertEqual(change["change"],change["one"]-change["eight"])
        self.assertEqual(change["change_lo"],4)


if __name__=="__main__":
    unittest.main()
