"""Positive and negative controls for this archive."""
import copy
import unittest
import json
import boundary
import budget_report
import verify as v

class BudgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=v.verify()
        cls.results=budget_report.calculate(cls.rows)
        cls.tables=cls.results["comparisons"]

    def test_receipts(self):
        for k,r in self.rows.items():
            make,_,n,b=v.SCENARIOS[k]
            self.assertEqual(len(r),len(make())*n*len(b.split()))

    def test_missing_receipt(self):
        meta=v.read((v.DATA/"duel.json").read_bytes())
        with self.assertRaises(ValueError):
            v.check_stage("duel",meta,self.rows["duel"][:-1],{})

    def test_generation_tamper(self):
        self.reject("live","pinned-discard",lambda c:c["generations"][1].__setitem__(0,1))

    def test_writer_tamper(self):
        self.reject("live","pinned-reuse",lambda c:c["steps"]["readstate"].update(writer=False))

    def reject(self,case,arm,tamper):
        meta=v.read((v.DATA/"duel.json").read_bytes())
        rows=copy.deepcopy(self.rows["duel"])
        tamper(next(r["catalog"] for r in rows if r["case"]==case and r["arm"]==arm))
        with self.assertRaises(ValueError):
            v.check_stage("duel",meta,rows,{})

    def test_ten_preserves_compact(self):
        self.assertEqual(self.results["disagreements"],[])
        self.assertEqual(self.results["exactly_matching_sequences"],194)
        for k in ("duel","stress","cut","bridge","twins"):
            self.assertEqual(self.tables[k+"/ten"]["individual"],self.tables[k+"/compact"]["individual"])

    def test_different_oid(self):
        self.assertEqual(self.tables["cut/two"]["worst"],14)
        self.assertEqual(self.tables["cut/four"]["worst"],12)
        self.assertEqual(self.tables["cut/six"]["worst"],0)

    def find(self,name,case,arm):
        return next(t for t in self.tables[name]["cases"] if t["case"]==case and t["arm"]=="pinned-"+arm)

    def test_reuse_detected(self):
        a=self.find("duel/compact","repeat","reuse")
        b=self.find("gate/lease","repeat","reuse")
        self.assertEqual(a["total"],[55,112])
        self.assertEqual(a["variant"]["generations"],[1]*6)
        self.assertEqual(b["total"],[55,53])
        self.assertEqual(b["variant"]["generations"],[1,2,2,2,2,2])
        self.assertEqual(b["delta"],[-5,3,0,0,0,0])

    def test_xmax_ablation(self):
        self.assertEqual(self.find("stress/six","off","between")["delta"][0],10)
        self.assertEqual(self.find("stress/ten","off","between")["delta"][0],0)

    def test_abstention(self):
        self.assertEqual(self.find("stress/three","high","before")["delta"],[0,0])
        self.assertEqual(self.find("stress/six","high","before")["delta"],[-5,-2])
        self.assertEqual(self.find("stress/tiny","medium","before")["delta"],[0,0])

    def test_identical_inputs(self):
        for k in ["silent","normal"]:
            info=boundary.pair(self.rows["detail"],k)
            self.assertTrue(info["matched"])
            self.assertEqual(info["thresholds"]["first"]["max_target_probability"],"5/16")
            self.assertEqual(info["thresholds"]["sequence"]["max_target_probability"],"7/16")
            self.assertEqual(info["observations"][0]["slot_and_table"]["count"],1199)
            self.assertEqual(info["observations"][0]["total_cost"],8.42)

    def test_archived_sql(self):
        for f,body in boundary.outputs(self.rows).items():
            self.assertEqual((v.HERE/f).read_bytes(),body)

    def test_tap(self):
        lines=(v.HERE/"core.tap").read_text().splitlines()
        self.assertEqual(lines[-2:],["1..243","# All 243 tests passed."])
        self.assertEqual(lines[2],"# nm -S 000000000000000a lab_slot")
        self.assertEqual([x.split()[:2] for x in lines[3:-2]],[["ok",str(k)] for k in range(1,244)])

    def test_report(self):
        self.assertEqual((v.HERE/"results.md").read_text(encoding="utf-8"),budget_report.render(self.results))
        self.assertEqual(json.loads((v.HERE/"results.json").read_bytes()),self.results)

if __name__=="__main__":
    unittest.main()
