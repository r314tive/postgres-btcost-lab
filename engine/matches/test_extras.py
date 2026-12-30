from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest
from zipfile import ZipFile

import extras


class Pack(unittest.TestCase):
    def test_sources(self):
        raw = extras.build()
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()),9)
            expected = "".join(sha256(z.read(k)).hexdigest()+"  "+k+"\n"
                               for k in sorted(z.namelist()) if k!="SHA256SUMS")
            self.assertEqual(z.read("SHA256SUMS").decode(),expected)
            for path in extras.FILES:
                self.assertEqual(z.read(path.name),path.read_bytes())

    def test_no_overwrite(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            target = folder/"copy.zip"
            def run(mode):
                return subprocess.run([sys.executable,"-B",extras.__file__,mode,target],
                                      cwd=folder,capture_output=True)
            self.assertEqual(run("--out").returncode,0)
            self.assertEqual(run("--check").returncode,0)
            b = bytearray(target.read_bytes())
            b[len(b)//2] ^= 1
            target.write_bytes(b)
            self.assertIn(b"different ZIP",run("--check").stderr)
            self.assertIn(b"FileExistsError",run("--out").stderr)
            self.assertEqual(target.read_bytes(),b)
