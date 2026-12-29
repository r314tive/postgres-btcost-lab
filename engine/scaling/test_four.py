from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import tarfile
import unittest

import four


def copy_epoch(path,change):
    """Use just the actual records read by the four-reader cross-check."""
    revised = False
    with tarfile.open(four.HERE/"runs/01.tar.gz","r:gz") as src, tarfile.open(path,"w:gz",compresslevel=1) as out:
        for item in src:
            if not (item.name.startswith("results/w1/0") and item.name.endswith(".json")):
                continue
            data = src.extractfile(item).read()
            r = json.loads(data)
            if r["build"] not in ("kfixed","kpool"):
                continue
            if not revised and r["build"]=="kpool":
                change(r)
                data = json.dumps(r).encode()
                revised = True
            item.size = len(data)
            out.addfile(item,io.BytesIO(data))
    assert revised


class DirectCheck(unittest.TestCase):
    def test_incomplete(self):
        with TemporaryDirectory() as work,redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(FileNotFoundError,"missing epoch 1"):
                four.report(Path(work))

    def test_baseline(self):
        with TemporaryDirectory() as work:
            path = Path(work)/"one.tar.gz"
            copy_epoch(path,lambda r:None)
            self.assertEqual(four.epoch(path,1),four.epoch(four.HERE/"runs/01.tar.gz",1))
            copy_epoch(path,lambda r:r.update(binary_sha="0"*64))
            with self.assertRaisesRegex(AssertionError,"server build"):
                four.epoch(path,1)


if __name__=="__main__":
    unittest.main()
