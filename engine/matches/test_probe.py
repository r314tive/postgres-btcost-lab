from itertools import product
from unittest import TestCase
import json
import re
import tarfile

import probe as p


class Workload(TestCase):
    def test_only_the_cutoff_changes(self):
        seen = set()
        for stage in p.STAGES:
            block = p.inputs(stage)[stage]
            self.assertEqual(len(block),2 if stage=="vcheck" else 6)
            for u in p.UPDATES:
                normalized,counts = set(),set()
                for case,(n,v) in p.cells(stage).items():
                    if n!=u:
                        continue
                    body = block[case+"-pinned-live.sql"]
                    self.assertNotIn(body,seen)
                    seen.add(body)
                    clean,k = re.subn(rb"719,1988\)<[0-9]+ THEN 7",b"constant",body)
                    self.assertEqual(k,1)
                    self.assertIn(f"719,1988)<{v-1} THEN 7".encode(),body)
                    self.assertIn(f"FOR i IN 1..{u} LOOP".encode(),body)
                    normalized.add(clean)
                    counts.add(1+sum((i-12)*719%1988<v-1 for i in range(12,2000)))
                self.assertEqual(len(normalized),1)
                if stage!="vcheck":
                    self.assertEqual(counts,{16,64,112})
        self.assertEqual(len(seen),38)

    def test_reversed_queue(self):
        for stage,(seed,n,builds) in p.STAGES.items():
            items = p.inputs(stage)[stage]
            seq = p.records.run_signal.schedule(items,builds,seed,n)
            self.assertEqual(len(seq),8 if stage=="vcheck" else 48)
            if stage!="vcheck":
                self.assertEqual([x[:3] for x in seq[:24]],[x[:3] for x in seq[:23:-1]])
                self.assertEqual(len({(x[0],x[2]) for x in seq}),24)

    def test_first_batch(self):
        sample = p.HERE.parent/"hosts/default/samples/1/y1.tar.gz"
        with tarfile.open(sample) as t:
            for f in t:
                if not re.search(r"/[0-9]{4}\.json$",f.name):
                    continue
                r = json.loads(t.extractfile(f).read())
                if (r["case"],r["build"])==("small","kfixed"):
                    data = r["catalog"]["steps"]["rotate"]
                    self.assertTrue(p.plans(data,"kfixed",473,6))
                    self.assertFalse(p.plans(data,"kfixed",473,16))
                    self.assertFalse(p.plans(data,"kfixed",715,6))
                    data["groups"][1]["workers"][2]["sessions"][3]["plans"][5][0]["Plan"]["V TIDs"] = 16
                    self.assertFalse(p.plans(data,"kfixed",473,6))
                    return
            self.fail("missing reference case")

    def test_accounting(self):
        fake = dict(native=(12,12,12,12),kpool=(11,11,11,11),
                    kfixed=(10,8,9,10),kknown=(10,8,7,10))
        rows = [dict(case=c,mode=m,build=b,arm=a,rep=i,rotation=j,predicted=True,
                     elapsed=fake[b]["ABCD".index(a)]) for c,m,b,a,i,j in
                product(p.cells("v1"),p.w.study.MODES,p.BUILDS,"ABCD",range(2),range(4))]
        result = list(p.prices(rows,"v1"))
        self.assertEqual(len(result),24)
        for r in result:
            self.assertEqual((r["gross"],r["cost"],r["net"],r["within"]),(3,2,1,1))
            self.assertEqual((r["control"],r["against_pool"],r["against_stock"]),(0,2,3))
        for bad in (rows[:-1],rows+rows[:1]):
            with self.assertRaisesRegex(ValueError,"incomplete or duplicate cells"):
                list(p.prices(bad,"v1"))
