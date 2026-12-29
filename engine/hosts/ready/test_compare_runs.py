from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import carry
import compare_runs as c


def mock(tag):
    return dict(bins={str(i):str(i+10) for i in range(10)},paths=b"plans",
                measured={tag+str(i) for i in range(12)})


def reading(t):
    return dict(value=t,**{f"r{i}":t for i in range(1,7)})


class PairTests(TestCase):
    def test_compare(self):
        a,b = mock("a"),mock("b")
        self.assertEqual(c.compare(a,b),[])
        b["bins"]["3"] = "different"
        self.assertEqual(c.compare(a,b),["3"])
        self.assertRaisesRegex(ValueError,"reused",c.compare,a,a)
        b["measured"].pop()
        b["measured"].add("a0")
        self.assertRaisesRegex(ValueError,"reused",c.compare,a,b)
        b["paths"] = b"other"
        self.assertRaisesRegex(ValueError,"paths",c.compare,a,b)

    def test_charges(self):
        d = {"times":{}}
        for m in c.MIXES:
            for g in ("wide","together"):
                for k,v in zip(("native","kfixed","stock"),(10,8,2)):
                    d["times"]["placement",g,m,k] = reading(v)
            for k,v in zip(("gross","cost","net"),(3,1,2)):
                d["times"]["rotation","elapsed",m,k] = reading(v)
        c.confirm([d])
        d["times"]["rotation","elapsed","packed","net"] = reading(1)
        self.assertRaisesRegex(ValueError,"replay",c.confirm,[d])
        d["times"]["placement","wide","even","stock"] = reading(1)
        self.assertRaisesRegex(ValueError,"saving",c.confirm,[d])

    def test_scale(self):
        for v in ([0],[-10,1],[0.001,0.008],[-1.001,1.3],[6,9],[-8,-5]):
            x = c.scale(v)
            self.assertLessEqual(x[0],min(v))
            self.assertGreaterEqual(x[-1],max(v))
            self.assertIn(0,x)
            self.assertLess(x[0],x[-1])
        self.assertRaisesRegex(ValueError,"schedule mean",c.observations,dict(reading(0),r2=5))

    def test_command(self):
        for args in (["--compare","a","b"],["--compare","a","b","--save","not-a-chart.zip"],
                     ["--compare","a","b","--kind","direct","--save","t.html"]):
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                carry.options(args)
        with TemporaryDirectory() as work:
            args = carry.options(["--compare","a","b","--save",str(Path(work)/"chart.html")])
            self.assertEqual(args.compare,[Path("a"),Path("b")])
