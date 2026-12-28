"""Check treatment placement, timing order and rejection of malformed samples."""
import copy
import unittest

import timing
import trial
import workloads


class TimingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = timing.cells()

    def test_program_is_unchanged_outside_bench(self):
        cases = workloads.twins((("silent",1061),))
        cases["silent-pinned-live.sql"] = workloads.concurrent("between")
        self.assertEqual(len(self.files),3)
        for name, src in self.files.items():
            trial.wrap(src.decode())
            self.assertEqual(src.count(b"\\echo STEP bench\n"),1)
            self.assertEqual(src.replace(timing.BLOCK.encode(),b""),cases[name.replace("timed-","silent-")])
            self.assertLess(src.index(b"\\echo CASE cold\n"),src.index(timing.BLOCK.encode()))
            self.assertLess(src.index(b"\\echo STEP bench\n"),src.index(b"DEALLOCATE bt_probe;"))
            self.assertEqual(src.count(b"PREPARE bt_probe("),3)
        live = self.files["timed-pinned-live.sql"]
        self.assertLess(live.index(b"SELECT dblink_exec('writer','BEGIN')"),live.index(timing.BLOCK.encode()))
        self.assertLess(live.index(b"\\echo STEP bench\n"),live.index(b"SELECT dblink_exec('writer','ROLLBACK')"))

    def test_counts_and_aggregation(self):
        self.assertIn("ARRAY[7,8,"+",".join(map(str,timing.ORDER))+"]",timing.BLOCK)
        self.assertIn(f"n constant integer := {timing.N};",timing.BLOCK)
        self.assertIn(f"warm constant integer := {timing.WARM};",timing.BLOCK)
        self.assertIn("EXECUTE cmd INTO STRICT got",timing.BLOCK)
        good = dict(before=2,after=3066,custom=0,n=500,warm=32,
                    batches=[dict(key=k,us=i+1,u_tids=500,v_tids=0,u_scans=500,v_scans=0)
                             for i,k in enumerate(timing.ORDER)])
        self.assertEqual(timing.means(good),{7:10/3,8:11/3})
        for field in ("before","after","custom","warm","n"):
            bad = copy.deepcopy(good)
            bad[field]+=1
            with self.assertRaises(ValueError):
                timing.means(bad)
        for field,value in (("us",float("nan")),("us",-1),("key",8),("v_tids",-1)):
            bad = copy.deepcopy(good)
            bad["batches"][0][field]=value
            with self.assertRaises(ValueError):
                timing.means(bad)


if __name__=="__main__":
    unittest.main()
