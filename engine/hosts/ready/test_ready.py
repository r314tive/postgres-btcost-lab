from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import contextlib
import io
import tarfile

import bench
import pack


class Package(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/"copy"
        self.root.mkdir()
        (self.root/"bin").mkdir()
        (self.root/"bin/app").write_bytes(b"example only")
        (self.root/"SHA256SUMS").write_bytes(
            (sha256(b"example only").hexdigest()+"  bin/app\n").encode())

    def test_hashes(self):
        bench.check_folder(self.root)
        (self.root/"bin/app").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"unchanged"):
            bench.check_folder(self.root)
        (self.root/"bin/app").unlink()
        with self.assertRaises(ValueError):
            bench.check_folder(self.root)

    def test_extra(self):
        (self.root/"bin/extra").touch()
        with self.assertRaises(ValueError):
            bench.check_folder(self.root)

    def test_untouched(self):
        with self.assertRaises(FileExistsError):
            bench.materialize(self.root,None,None,())
        bench.check_folder(self.root)

    def test_distinct_servers(self):
        copy = self.root.parent/"other"
        pack.copy_item(self.root,copy)
        self.assertEqual(pack.contents(self.root),pack.contents(copy))
        (copy/"bin/app").write_bytes(b"other")
        self.assertNotEqual(pack.contents(self.root),pack.contents(copy))
        bench.check_folder(self.root)

    def test_archive(self):
        a,b = (self.root.parent/n for n in ("one.tar.gz","two.tar.gz"))
        with contextlib.redirect_stdout(io.StringIO()):
            pack.archive(self.root,a)
            pack.archive(self.root,b)
            with self.assertRaises(FileExistsError):
                pack.archive(self.root,a)
        self.assertEqual(a.read_bytes(),b.read_bytes())
        with tarfile.open(a) as t:
            self.assertEqual(t.getnames(),["btcost-ready/SHA256SUMS","btcost-ready/bin/app"])
            self.assertEqual(t.extractfile("btcost-ready/bin/app").read(),b"example only")
