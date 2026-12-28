"""Positive and negative controls for the archived experiments."""
import copy
import unittest
import audit
from trial import require
import report
from paired import measure


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=audit.verify()
        cls.results=report.report(cls.rows)

    def test_skip_missing_job(self):
        meta=audit.read((audit.DEST/"dev.json").read_bytes())
        with self.assertRaises(ValueError):
            audit.check_stage("dev",meta,self.rows["dev"][:-1],{})

    def test_core_suite_binary_and_count(self):
        manifest=audit.read((audit.HERE/"compact-freeze.json").read_bytes())
        lines=(audit.HERE/"core.tap").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[1],"# postgres SHA256 "+manifest["binaries"]["compact"])
        self.assertEqual(lines[-2:],["1..243","# All 243 tests passed."])
        self.assertEqual([line.split()[:2] for line in lines[3:-2]],
                         [["ok",str(i)] for i in range(1,244)])

    def test_changed_coverage(self):
        meta=audit.read((audit.DEST/"dev.json").read_bytes())
        rows=copy.deepcopy(self.rows["dev"])
        event=next(e for r in rows if r["build"]=="trace" for e in r["catalog"]["events"] if "dead" in e)
        event["covered"]=event["dead"]+1
        with self.assertRaises(ValueError):
            audit.check_stage("dev",meta,rows,{})

    def test_detect_instrumentation_drift(self):
        meta=audit.read((audit.DEST/"dev.json").read_bytes())
        rows=copy.deepcopy(self.rows["dev"])
        row=next(r for r in rows if r["build"]=="trace")
        row["plans"]["cold"]["Plan"]["Shared Hit Blocks"]+=1
        with self.assertRaises(ValueError):
            audit.check_stage("dev",meta,rows,{})

    def test_first_hint(self):
        for arm,marked,covered,heap in [("pinned-before",6,1199,1),("pinned-after",0,0,19)]:
            data=[z for z in self.results["traces"]["dev"] if z["case"]=="t002844" and z["arm"]==arm]
            self.assertEqual(len(data),2)
            for x in data:
                self.assertEqual((x["leaves"],x["candidates"],x["heap"]),(1,1200,19))
                self.assertEqual((x["marked"],x["covered"],x["later_heap"]),(marked,covered,heap))

    def test_same_block_count_different_outcome(self):
        traces=self.results["traces"]["collision"]
        match=[z for z in traces if z["case"].startswith("u") and z["arm"]=="pinned-after"]
        self.assertEqual(len(match),4)
        for z in match:
            self.assertEqual((z["leaves"],z["stats"]["blocks"],z["marked"]),(2,4,0))
        earlier=next(z for z in traces if z["case"]=="t002844" and z["arm"]=="pinned-before")
        self.assertEqual((earlier["leaves"],earlier["stats"]["blocks"],earlier["marked"]),(1,4,6))

    def test_reinsert_disqualifies_guard(self):
        self.assertEqual(self.results["failures"]["guard"],["reinsert/guard"])
        self.assertFalse(self.results["guard_pass"])
        self.assertEqual(self.results["comparisons"]["reinsert/guard"]["summary"]["max_delta"],12)
        self.assertEqual(self.results["comparisons"]["repair/compact"]["summary"]["losses"],0)

    def test_known_bad_candidates_rejected(self):
        for name in ("pulse","seen","proxy"):
            self.assertTrue(self.results["failures"][name])
        self.assertTrue(self.results["compact_pass"])

    def test_overhead_pair_counts(self):
        for modes in self.results["timing"].values():
            for record in modes.values():
                self.assertEqual(record["pairs"],16)
                self.assertGreaterEqual(record["ci95_coverage"],0.95)

    def test_no_overlapping_fresh_inputs(self):
        key=audit.fixtures.design.key
        a=set(map(key,audit.fixtures.new_params().values()))
        b=set(map(key,audit.compact.params().values()))
        self.assertEqual((len(a),len(b),len(a&b)),(16,12,0))


if __name__=="__main__":
    unittest.main()
