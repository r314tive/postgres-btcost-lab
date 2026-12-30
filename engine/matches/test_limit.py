from itertools import product
from pathlib import Path
from unittest import TestCase
import json
import re
import struct
import tarfile

import analyze_column as m
import check_limit as c


class Inputs(TestCase):
    def test_tables(self):
        seen = set()
        for stage,(seed,n,builds) in m.STAGES.items():
            block = m.inputs(stage)[stage]
            queue = m.records.run_signal.schedule(block,builds,seed,n)
            self.assertEqual(len(queue),16 if stage==m.CONTROL else 128)
            if n==2:
                self.assertEqual([j[:3] for j in queue[:64]],[j[:3] for j in queue[:63:-1]])
            for u in m.UPDATES:
                clean = set()
                for case,(rank,v,s) in m.cells(stage).items():
                    if rank!=u:
                        continue
                    body = block[case+"-pinned-live.sql"]
                    self.assertNotIn(body,seen)
                    seen.add(body)
                    column = b"ANALYZE acct (tenant, code, ver, pad);" if s=="with" else \
                             b"ANALYZE acct (tenant, code, pad);"
                    self.assertEqual(body.count(column),1)
                    self.assertEqual(body.count(b"ANALYZE acct"),1)
                    self.assertIn(f"719,1988)<{v-1} THEN 7".encode(),body)
                    same,k = re.subn(rb"719,1988\)<[0-9]+ THEN 7",b"constant",body)
                    self.assertEqual(k,1)
                    clean.add(same.replace(column,b"analyze"))
                self.assertEqual(len(clean),1)
        self.assertEqual(len(seen),100)

    def test_frequency(self):
        def calc(u,n):
            freq = struct.unpack("=f",struct.pack("=f",n/12000))[0]
            return m.projected(n,"with",m.PAGES[u],189,12000,freq)
        for u,n,rows in ((473,124,12381),(715,121,12635)):
            self.assertEqual(calc(u,n)[0],rows)
            self.assertLess(calc(u,n)[1],128)
            self.assertGreater(calc(u,n+1)[1],128)
            self.assertEqual(m.projected(n,"without",m.PAGES[u],189,12000,None),(rows,None))
        for s,f in (("with",None),("with",125/12000),("without",124/12000)):
            with self.assertRaises(ValueError):
                m.projected(124,s,195,189,12000,f)

    def test_control_from_another_experiment(self):
        from tempfile import TemporaryDirectory
        import shutil
        prior = m.HERE.parent/"hosts/portable/short/vcheck"
        with TemporaryDirectory() as work:
            folder = Path(work)/m.CONTROL
            shutil.copytree(prior,folder)
            with self.assertRaisesRegex(ValueError,"source"):
                m.read(folder)
            (folder/"clock.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"file digests"):
                m.read(folder)

    def test_earlier_plans(self):
        want = {"small","broad","common","hidden"}
        with tarfile.open(m.HERE.parent/"hosts/default/samples/1/y1.tar.gz") as t:
            for f in t:
                if not Path(f.name).stem.isdecimal():
                    continue
                r = json.load(t.extractfile(f))
                name = r["case"]
                if r["build"]!="kknown" or name not in want:
                    continue
                want.remove(name)
                a = r["catalog"]["steps"]["rotate"]
                if name in ("small","broad"):
                    u,n = (473,6) if name=="small" else (715,103)
                    self.assertTrue(m.decisions(a,"kknown",u,n,"with",n)["predicted"])
                    self.assertFalse(m.decisions(a,"kknown",u,n+1,"with",n)["predicted"])
                    self.assertFalse(m.decisions(a,"kknown",u,n,"with",130)["estimate_agrees"])
                else:
                    # Use only the observed counts. These histories have 1,129 updates.
                    s,e = ("with",439) if name=="common" else ("without",None)
                    d = m.decisions(a,"kknown",473,129,s,e)
                    self.assertFalse(d["predicted"])
                    self.assertEqual(d["choose7"],0)
                    self.assertEqual(d["open7"],0 if s=="with" else d["live7"]//32)
        self.assertFalse(want)


class Costs(TestCase):
    @staticmethod
    def sample():
        fake = dict(native=(12,12,12,12),kpool=(11,11,11,11),
                    kfixed=(10,8,9,10),kknown=(10,8,7,10))
        rows = [dict(case=k,mode=t,build=b,arm=a,rep=i,rotation=j,elapsed=fake[b]["ABCD".index(a)])
                for k,t,b,a,i,j in product(m.cells("j1"),c.MIXES,m.BUILDS,"ABCD",range(2),range(4))]
        checks = [dict(case=k,build=b,rep=i,analyze_us=10000 if k.endswith("with") else 7000)
                  for k,b,i in product(m.cells("j1"),m.BUILDS,range(2))]
        return rows,checks

    def test_pay_once(self):
        rows,checks = self.sample()
        result = list(m.prices(rows,checks,"j1"))
        self.assertEqual(len(result),64)
        for r in result:
            self.assertEqual((r["gross"],r["cost"],r["net"],r["within"]),(3,2,1,1))
            self.assertEqual((r["control"],r["against_pool"],r["against_stock"]),(0,2,3))
            self.assertAlmostEqual(r["paid_within"],.9 if r["stats"]=="with" else .93)
        for bad in (rows[:-1],rows+rows[:1]):
            with self.assertRaisesRegex(ValueError,"blocks"):
                list(m.prices(bad,checks,"j1"))
        with self.assertRaisesRegex(ValueError,"cluster counts"):
            list(m.prices(rows,checks[:-1]+checks[:1],"j1"))

    def test_step(self):
        items = list(m.prices(*self.sample(),"j1"))
        rows = [dict(r,stage=stage) for stage in c.ROUNDS for r in items]
        for r in rows:
            shift = 0 if r["stats"]=="without" else (.5 if r["entries"]==m.LAST[r["updates"]] else 2)
            r["within"] += shift
            r["paid_within"] += shift
            r["live"] -= shift
            r["paid_live"] -= shift
        tab = dict(c.effects(rows))
        self.assertEqual(tab[473,"packed","within",125,"step"],(1.5,)*6)
        self.assertEqual(tab[715,"packed","within",122,"step"],(1.5,)*6)
        for v in tab[473,"packed","paid_within",125,"with-without"]:
            self.assertAlmostEqual(v,1.97)
        with self.assertRaisesRegex(ValueError,"missing or duplicate time"):
            list(c.effects(rows[:-1]+rows[:1]))
