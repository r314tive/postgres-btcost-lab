"""Negative controls for the archived comparison and its offline replay."""
import copy
import gzip
from pathlib import Path
import unittest

import bridge
import cycle
import decisions
import evidence
import horizon
import paired
import seen
import series
from trial import sha
from witness import extract


class TestArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = evidence.verify()
        cls.folder = evidence.SAVED
        cls.meta = evidence.load((cls.folder/"matrix.json").read_bytes())

    def test_patches(self):
        src = (self.folder.parent.parent/"snapshot/project.patch").read_bytes()
        for module in (bridge,seen):
            patch = self.folder.parent/"patches"/(module.__name__+".patch")
            self.assertEqual(module.render(src),patch.read_bytes())

    def test_missing_and_duplicate(self):
        rows = self.data["matrix"]
        for invalid in [rows[:-1], [rows[1],*rows[1:]]]:
            with self.assertRaises(ValueError):
                evidence.validate("matrix", self.meta, invalid, self.folder, {}, rows[0]["cli_sha"])

    def test_receipt_must_describe_the_selected_job(self):
        rows = self.data["matrix"]
        for change in ({"binary_sha":"0"*64},{"source_sha":"0"*64},{"script_sha":"0"*64},
                       {"result":dict(keys=[],pins=0)}, {"config_sha":"0"*64},
                       {"wb":dict(rows[0]["wb"],status="failed")}):
            bad = [dict(rows[0],**change)] + rows[1:]
            with self.assertRaises(ValueError):
                evidence.validate("matrix",self.meta,bad,self.folder,{},rows[0]["cli_sha"])

    def test_aa_must_detect_drift(self):
        rows = copy.deepcopy(self.data["aa"])
        rows[0]["plans"]["hot"]["Plan"]["Shared Hit Blocks"] += 1
        meta = evidence.load((self.folder/"aa.json").read_bytes())
        with self.assertRaisesRegex(ValueError,"A/A drift"):
            evidence.validate("aa",meta,rows,self.folder,{},rows[0]["cli_sha"])

    def test_protection_uses_the_matching_regime(self):
        x = self.data
        warm = cycle.compare(x["bridge"],x["matrix"],"bridge","project")
        initial = cycle.compare(x["initial"],x["initial"],"bridge","project")
        out = cycle.decide(warm,initial)
        self.assertTrue(out["protected"])
        self.assertFalse(out["eligible"])
        self.assertEqual((out["warm_losses"],out["first_losses"]),(0,3))
        guard = next(p for p in initial if p["case"]==paired.GUARD and
                     p["arm"]==paired.RA and p["key"]=="hot")
        self.assertEqual((guard["before"],guard["after"]),(8,8))
        guard.update(after=9,delta=1)
        self.assertFalse(cycle.decide(warm,initial)["protected"])

    def test_hot_prior_is_charged_once(self):
        pairs = decisions.pairs(self.data,"prior7","seen","prior7")
        pair = next(x for x in pairs if x["case"]=="t002844" and x["arm"]==paired.RA)
        self.assertEqual(decisions.score([pair])["including_prior"],[35,28])

    def test_plan_order(self):
        for name,sql in horizon.cells().items():
            script = extract(sql,"hot")
            release = script.index(b"ROLLBACK PREPARED")
            self.assertEqual(release < script.index(b"OBS prior"), "before" in name)
            self.assertLess(release,script.index(b"PREPARE bt_probe"))
            self.assertNotIn(b"DROP INDEX",script)

    def test_series_shape(self):
        src = evidence.design.matrix.build()["t002844-released-analyze.sql"]
        body = series.program(src)
        self.assertEqual(body.count(b"\\qecho VISIT "),15)
        self.assertNotIn(b"/dev/null",body)
        self.assertLess(body.index(b"VISIT 16"),body.index(b"CASE cold"))
        with self.assertRaises(ValueError):
            series.parse("VISIT 3\n")

    def test_holdout_was_capped_before_use(self):
        directory = self.folder.parent/"frozen"
        old = evidence.load((directory/"holdout-original.json").read_bytes())
        frozen = evidence.load((directory/"holdout.json").read_bytes())
        self.assertEqual(frozen["hashes"],evidence.freeze.recipe())
        self.assertEqual(old["seed"],frozen["seed"])
        self.assertEqual(old["binaries"],frozen["binaries"])
        self.assertEqual(sum(p["n"]>2000 for p in old["fixtures"].values()),4)
        for p in old["fixtures"].values():
            p["n"] = min(2000,p["n"])
        self.assertEqual(old["fixtures"],frozen["fixtures"])

    def test_external_prefix_replay(self):
        root = self.folder.parent
        spec = evidence.load((root/"results.json").read_bytes())["witnesses"]
        rows = [evidence.load(s) for s in gzip.decompress((root/"rechecked.jsonl.gz").read_bytes()).splitlines()]
        required = {(test,build) for test in spec for build in ("project",test.split("/")[1])}
        self.assertEqual(len(rows),len(required))
        self.assertEqual({(r["test"],r["build"]) for r in rows},required)
        for r in rows:
            w = spec[r["test"]]
            stage,build = r["test"].split("/")
            expected = w["before" if r["build"]=="project" else "after"]
            self.assertEqual(r["sql_sha"],sha((root/w["file"]).read_bytes()))
            self.assertEqual(r["expected"],expected)
            self.assertEqual(r["buffers"],expected)
            obs = paired.measure(r["plan"])
            self.assertEqual(obs,(expected,r["shape"]))
            matches = [z for z in self.data[stage] if z["case"]==w["case"] and
                       z["arm"]==w["arm"] and z["build"]==r["build"]]
            self.assertTrue(matches)
            for z in matches:
                self.assertEqual(z["binary_sha"],r["binary_sha"])
                self.assertEqual(obs,paired.measure(z["plans"][w["key"]]))


if __name__=="__main__":
    unittest.main()
