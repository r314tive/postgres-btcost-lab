from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import machine
import workload as w
import readback


class Layout(unittest.TestCase):
    def test_cpu_list(self):
        self.assertEqual(machine.cpulist("6,2-4,9,7"),[2,3,4,6,7,9])
        for bad in ("","-1","1-0","0,0","0-2,2","3a"):
            with self.assertRaises(ValueError):
                machine.cpulist(bad)

    def test_avoid_siblings(self):
        with patch.object(machine,"topology",lambda i:dict(siblings=[i&~1,i|1])):
            self.assertEqual(machine.select(range(1,14)),[1,2,4,6,8,10])
            with self.assertRaises(ValueError):
                machine.select(range(10))
            self.assertEqual(machine.select(range(10),"2-7"),list(range(2,8)))
        for spec in ("1-5","0-5","1-7","1-5,1024"):
            with self.assertRaises(ValueError):
                machine.select(set(range(1,8))|{1024},spec)

    def test_no_inferred_metal(self):
        cpus = list(range(6))
        data = dict(cpus=cpus,topology=[dict(cpu=c,siblings=[c]) for c in cpus],idle="default",
                    kind="unknown",container="none",vm="unavailable",hypervisor=False,wsl=False,
                    virtual_dmi=False,clock="tsc")
        machine.validate(data)
        self.assertEqual((machine.hints(data),data["kind"]),([],"unknown"))
        for k,v in (("virtual_dmi",True),("wsl",True),("hypervisor",True),
                    ("container","docker"),("vm","kvm"),("clock","kvm-clock")):
            with self.assertRaisesRegex(ValueError,"conflicts"):
                machine.validate(dict(data,kind="direct",**{k:v}))

    def test_design(self):
        self.assertEqual(w.POLICIES,("wide","four","together","across","half","one","apart","three"))
        self.assertEqual([w.readers(k) for k in range(8)],[4,4,4,4,4,1,1,3])
        self.assertIn(b"n=code==FREE ? 3 : (code<ONE ? 4 : 1);",w.program())
        self.assertEqual(w.frozen(),w.p.frozen())
        self.assertEqual(w.allowed([1,3,5,7,8,11],"three",0,3,2,1),[1,3,5,7,8,11])
        for n in (1,3,4):
            for m,_,_,hot,_ in w.study.design(1,1,1,n):
                self.assertEqual(sum(w.study.counts(n,960//n,m,hot)),240)

    def test_partial_series(self):
        with TemporaryDirectory() as work, self.assertRaisesRegex(ValueError,"six rounds"):
            readback.series(Path(work))


if __name__=="__main__":
    unittest.main()
