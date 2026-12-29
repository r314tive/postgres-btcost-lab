from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
import contextlib
import io
import tarfile

import carry


def archive(name,kind=tarfile.REGTYPE):
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode="w:gz") as t:
        m = tarfile.TarInfo(name)
        m.type = kind
        m.mode = 0o755
        m.size = 3
        t.addfile(m,io.BytesIO(b"abc"))
    return out.getvalue()


class Carry(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_select(self):
        a = carry.options(["--kind","unknown"])
        self.assertIsNone(a.save)
        p = self.root/"host.zip"
        b = carry.options(["--kind","guest","--save",str(p)])
        self.assertEqual(b.save,p)
        self.assertTrue(carry.options(["--finish","--save",str(p)]).finish)
        p.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError,"new file"):
            carry.options(["--kind","guest","--save",str(p)])
        self.assertEqual(p.read_bytes(),b"old")
        self.assertEqual(carry.options(["--check",str(p)]).check,p)

    def test_modes(self):
        for args in (["--check","a","--save","b"],["--finish"],["--from-samples","a"],
                     ["--check","a","--kind","guest"],["--finish","--cpus","2","--save","d"]):
            with self.assertRaises(SystemExit),contextlib.redirect_stderr(io.StringIO()):
                carry.options(args)

    def test_files(self):
        root = carry.install(archive("btcost-ready/source/lab"),self.root)
        self.assertEqual((root/"source/lab").read_bytes(),b"abc")
        self.assertRaises(FileExistsError,carry.install,archive("btcost-ready/source/lab"),self.root)
        carry.install(archive("btcost-ready/bench.py"),self.root,only_source=True)
        self.assertFalse((root/"bench.py").exists())
        for data in (archive("other/b"),archive("btcost-ready/../b"),
                     archive("btcost-ready/link",tarfile.SYMTYPE)):
            with self.assertRaises(ValueError):
                carry.install(data,self.root)

    def test_zip(self):
        p = self.root/"sample.pyz"
        items = {n:n.encode() for n in carry.FILES}
        with ZipFile(p,"x") as z:
            for n,data in items.items():
                z.writestr(n,data)
            z.writestr("SHA256SUMS",carry.manifest(dict(items,**{"keep.py":b"old"})))
        self.assertRaisesRegex(ValueError,"checksums",carry.payload,p)
