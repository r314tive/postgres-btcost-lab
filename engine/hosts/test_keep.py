from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
import tarfile

import keep


class Save(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_published_source(self):
        kit = Path(__file__).with_name("btcost-linux.tar.gz")
        with tarfile.open(kit) as t:
            def read(n):
                return t.extractfile(n.replace("source/","btcost-linux/",1)).read()
            data = dict(keep.pinned(read))
            self.assertEqual(len(data),128)
            self.assertEqual(data["source/engine/confidence/patches/native.patch"],b"")
            with self.assertRaisesRegex(ValueError,"changed source"):
                dict(keep.pinned(lambda n:b"x" if n.endswith("/run.py") else read(n)))

    def test_unknown_kit(self):
        with self.assertRaisesRegex(ValueError,"different Linux kit"):
            dict(keep.pinned(lambda n:b"0  outside\n"))

    def test_unfinished(self):
        a = self.root/"source"
        a.mkdir()
        (a/"SHA256SUMS").write_bytes(b"fixture")
        records = self.root/"samples"
        records.mkdir()
        with patch.object(keep,"KIT",keep.digest(b"fixture")):
            with self.assertRaisesRegex(ValueError,"six schedules"):
                keep.local(self.root,records)
            for name in keep.samples():
                p = self.root/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(b"fixture")
            self.assertEqual(keep.local(self.root,records)("samples/6/t6.tar.gz"),b"fixture")
            (records/"6/t6.tar.gz").unlink()
            with self.assertRaisesRegex(ValueError,"incomplete"):
                keep.local(self.root,records)

    def test_previous_copy(self):
        old = self.root/"old.zip"
        old.write_bytes(b"preserve")
        with self.assertRaises(FileExistsError):
            keep.save(old,self.root,[])
        self.assertEqual(old.read_bytes(),b"preserve")

    def test_zip_content(self):
        names = [f"entry{i}" for i in range(188)]
        for n in names:
            (self.root/n).write_bytes(n.encode())
        a,b = (self.root/n for n in ("one","two"))
        for target in (a,b):
            keep.save(target,self.root,names)
        self.assertEqual(a.read_bytes(),b.read_bytes())
        with ZipFile(a) as z:
            with self.assertRaisesRegex(ValueError,"additional"):
                keep.compare(z,self.root,names[:-1])
            (self.root/"entry3").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"mismatch"):
                keep.compare(z,self.root,names)

    def test_contrasts(self):
        v = {}
        for layout,time in (("wide",10),("together",6)):
            for mode in ("even","packed"):
                for key,val in (("native",time),("kfixed",time-1),("rule",.5),("stock",1)):
                    v["placement",layout,mode,key] = (val,)*6
            v["placement",layout,"difference","scatter_B"] = (time,)*6
        for key,val in (("gross",2),("cost",.75),("net",1.25)):
            v["rotation","elapsed","packed",key] = (val,)*6
        result = keep.note("unknown",v)
        self.assertIn(b"+4.000 | 6/6",result)
        self.assertIn(b"leaving +1.250",result)
        v["rotation","elapsed","packed","net"] = (.5,)*6
        with self.assertRaisesRegex(ValueError,"replay accounting"):
            keep.note("guest",v)
