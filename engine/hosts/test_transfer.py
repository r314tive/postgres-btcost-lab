from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import csv
import json

from portable import check_transfer as t


class Transfer(TestCase):
    def test_schedules(self):
        note = (t.HERE/"direct.md").read_text(encoding="utf-8")
        with (t.HERE.parent/"tables/default/estimates.csv").open(newline="") as f:
            found = [r for r in csv.DictReader(f) if r["test"]=="placement" and
                     r["mix"]=="packed" and r["metric"]=="stock" and r["group"] in ("wide","together")]
        self.assertEqual(len(found),2)
        for v in found:
            label = {"wide":"Six shared CPUs","together":"Four pairs"}[v["group"]]
            values = [f"{float(v['r'+str(i)]):+.3f}".replace("-","−") for i in range(1,7)]
            self.assertIn("| "+" | ".join([label,*values])+" |",note)

    def test_duration(self):
        costs = dict.fromkeys(["test_s","full_s","all_s","builder_s","pack_s","offline_s",
                              "fetch_s","pilot_s","generic_pilot_s","generic_control_s",
                              "generic_pause_s","generic_test_s","generic_full_s",
                              "generic_save_s","generic_verify_s"],10)
        t.timings(dict(costs,generic_all_s=31))
        self.assertRaisesRegex(ValueError,"elapsed seconds",t.timings,costs)
        self.assertRaisesRegex(ValueError,"application time",t.timings,dict(costs,generic_all_s=20))

    def test_receipts(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            for name in t.FULL+t.SHORT:
                for key in t.ROUNDS if name in t.FULL else ("check",):
                    d = folder/name/key
                    d.mkdir(parents=True)
                    r = {x+key+".tar.gz":t.digest((name+key+x).encode()) for x in "ty"}
                    (d/"files.json").write_text(json.dumps(r))
            t.uniqueness(folder)
            old,copy = (folder/name/"6/files.json" for name in ("source","generic"))
            right = json.loads(copy.read_bytes())
            right["t6.tar.gz"] = json.loads(old.read_bytes())["t6.tar.gz"]
            copy.write_text(json.dumps(right))
            self.assertRaisesRegex(ValueError,"duplicate sample",t.uniqueness,folder)

    def test_reference(self):
        hashes = {n:t.digest(b"sample") for n in ("estimates.csv","orders.csv","histories.csv",
                  "percent.csv","training.csv","stages.csv","local.html")}
        for name in ("paths.csv","decisions.csv"):
            hashes[name] = t.digest((t.HERE.parent/"tables/default"/name).read_bytes())
        t.reference_files(hashes)
        hashes["decisions.csv"] = t.digest(b"change")
        self.assertRaisesRegex(ValueError,"plans and decisions",t.reference_files,hashes)
        del hashes["decisions.csv"]
        self.assertRaisesRegex(ValueError,"nine reports",t.reference_files,hashes)

    def test_differences(self):
        d = {}
        for layout,p,base in (("wide",2,12),("together",1,9)):
            def vector(m,k,v):
                d["placement",layout,m,k] = (v,)*6
            for m in ("even","packed"):
                for k,v in (("native",base),("kpool",base),("kfixed",7),("stock",base-7),
                            ("rule",base-7),("within",base-7),("control",0)):
                    vector(m,k,v)
                for k,v in (("gross",4),("net",3),("cost",1),("control",0),("within",3)):
                    d["rotation","elapsed",m,k] = (v,)*6
            for a in "AB":
                vector("difference","scatter_"+a,p)
        rows = list(t.comparisons("example",d))
        self.assertEqual([(r["mean_us"],r["positive"]) for r in rows[:3]],[(3,6),(2,6),(1,6)])
        records = d.copy()
        records["placement","wide","even","kpool"] = (30,)*6
        with self.assertRaisesRegex(ValueError,"allocator control"):
            list(t.comparisons("example",records))
        records = d.copy()
        records["rotation","elapsed","packed","net"] = (2,)*6
        with self.assertRaisesRegex(ValueError,"replay cost"):
            list(t.comparisons("example",records))
        d["placement","wide","packed","stock"] = (0,)*6
        with self.assertRaisesRegex(ValueError,"live saving"):
            list(t.comparisons("example",d))
