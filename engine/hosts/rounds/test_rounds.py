from contextlib import redirect_stderr
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import os
import sys

import rounds as r


class Copies(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/"bt"
        self.out = self.root.parent/"saved"
        self.lines = []
        self.enter(redirect_stderr(StringIO()))
        self.enter(patch.object(r,"echo",self.lines.append))
        if os.name!="posix":
            self.enter(patch.object(r,"sync"))

    def enter(self,context):
        context.__enter__()
        self.addCleanup(context.__exit__,None,None,None)

    def inputs(self,code=""):
        lines = []
        for stage in r.rounds(code):
            data = {n:b"record" for n in r.names(stage)-{"files.json"}}
            data["binaries.json"] = json.dumps({str(i):r.digest(bytes([i])) for i in range(10)}).encode()
            if code:
                data["clock.json"] = json.dumps(dict(stage=stage,source="one")).encode()
                marker = f"{stage} verified 16 clusters, 4096 blocks"
            else:
                data["wall_ns.json"] = json.dumps({"t"+stage:1,"y"+stage:1,"pgbench":1}).encode()
                marker = f"Saved round {stage}"
            data["files.json"] = json.dumps({k:r.digest(v) for k,v in data.items()}).encode()
            lines.append((marker+"\n").encode())
            where = ["test","full"] if stage=="check" else [code or "full"]
            for folder in where:
                place = self.root/folder/"samples"/stage
                place.mkdir(parents=True)
                for k,v in data.items():
                    (place/k).write_bytes(v)
        return lines

    def test_completed_and_finish(self):
        lines = self.inputs()
        for code in r.STUDIES.values():
            if code:
                lines = self.inputs(code)
            log = [b"BEGIN t1\n",b"tcheck verified 8 clusters, 1024 blocks\n",*lines]
            out = self.out/(code or "main")
            self.out.mkdir(exist_ok=True)
            self.lines.clear()
            r.capture(log,out,code,self.root)
            self.assertEqual(self.lines,log)
            for s in r.rounds(code):
                origin = self.root/(code or "full")/"samples"/s
                self.assertEqual(r.read(out/s,s),r.read(origin,s))
            if not code:
                r.capture(lines[1:],self.out/"finish",code,self.root)

    def test_cut_short_then_retry(self):
        lines = self.inputs()
        with self.assertRaisesRegex(ValueError,"checked 3 of 7"):
            r.capture(lines[:3],self.out,"",self.root)
        self.assertEqual({p.name for p in self.out.iterdir()},{"check","1","2"})
        self.assertRaises(FileExistsError,r.capture,lines,self.out,"",self.root)
        first = r.read(self.out/"1","1")
        self.assertEqual(first,r.read(self.root/"full/samples/1","1"))
        r.capture(lines,self.out.parent/"another","",self.root)
        self.assertEqual(first,r.read(self.out/"1","1"))

    def test_changed_input(self):
        lines = self.inputs("j")
        src = self.root/"j/samples/j2"
        file = src/"machine.json"
        file.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError,"hashes"):
            r.capture(lines,self.out,"j",self.root)
        self.assertFalse((self.out/"j2").exists())
        sums = src/"files.json"
        values = json.loads(sums.read_bytes())
        values[file.name] = r.digest(file.read_bytes())
        sums.write_text(json.dumps(values),encoding="ascii")
        with self.assertRaisesRegex(ValueError,"changed setup"):
            r.capture(lines,self.out.parent/"repeat","j",self.root)

    def test_unexpected_or_extra(self):
        lines = self.inputs("v")
        for i,log in enumerate((lines[1:],lines[:2]+lines[1:],lines[:1]+lines[2:])):
            with self.assertRaisesRegex(ValueError,"unexpected schedule"):
                r.capture(log,self.out.parent/str(i),"v",self.root)
        self.assertRaises(ValueError,r.capture,lines,self.root/"copy","v",self.root)
        r.capture(lines,self.out,"v",self.root)
        (self.out/"v1/other").write_bytes(b"extra")
        self.assertRaises(ValueError,r.check,self.out,"v",False)

    def test_failed_flush(self):
        lines = self.inputs("g")
        with patch.object(r,"sync",side_effect=[None,None,None,None,OSError("disk full")]):
            self.assertRaises(OSError,r.capture,lines,self.out,"g",self.root)
        self.assertEqual({p.name for p in self.out.iterdir()},{"gcheck"})
        r.read(self.out/"gcheck","gcheck")

    def test_old_output_still_drains_input(self):
        lines = self.inputs()
        self.out.mkdir()
        self.enter(patch.object(sys,"argv",["rounds.py",str(self.out)]))
        self.enter(patch.object(sys,"platform","linux"))
        self.enter(patch.object(os,"geteuid",return_value=1000,create=True))
        self.enter(patch.object(os,"umask"))
        self.enter(patch.object(sys,"stdin",SimpleNamespace(buffer=BytesIO(b"".join(lines)))))
        self.assertEqual(r.main(),1)
        self.assertEqual(self.lines,lines)
        self.assertEqual(list(self.out.iterdir()),[])
