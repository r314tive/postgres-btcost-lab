"""Corrupt copies of the short control run. Even a new digest must not hide a bad result."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json
import shutil

import readback
from workload import HERE,records,parts,digest


def write(path,doc):
    path.write_bytes(json.dumps(doc).encode())


def alter(path,change):
    data = json.loads(path.read_bytes())
    change(data)
    write(path,data)


def rehash(path):
    write(path/"files.json",{p.name:digest(p.read_bytes())
                             for p in path.iterdir() if p.name!="files.json"})


class Records(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sample = Path(temp.name)/"check"
        shutil.copytree(HERE/"default/samples/check",self.sample)

    def rejected(self,reason):
        rehash(self.sample)
        with redirect_stdout(StringIO()),self.assertRaisesRegex(ValueError,reason):
            readback.read(self.sample)

    def change_block(self,i,change):
        runner,stage,sql = list(parts("check"))[i]
        path = self.sample/(stage+".tar.gz")
        data = self.sample.parent/"lab"
        records.unpack(path,data,sql,runner.fixture.STAGES)
        alter(data/"results"/stage/"0000.json",change)
        path.unlink()
        records.pack(data,path,sql,runner.fixture.STAGES)

    def test_control(self):
        with redirect_stdout(StringIO()):
            s = readback.read(self.sample)
        self.assertEqual([x["clusters"] for x in s.cost],[8,8])

    def test_bad_label(self):
        alter(self.sample/"machine.json",lambda d:d.update(kind="direct"))
        self.rejected("conflicts with VM")

    def test_missing_invocation(self):
        alter(self.sample/"pgbench.json",lambda d:d[0]["rows"].pop())
        self.rejected("schedule")

    def test_wrong_server(self):
        alter(self.sample/"binaries.json",lambda d:d.update(native="e"*64))
        self.rejected("unexpected server")

    def test_answer(self):
        def wrong(d):
            d["result"]["keys"][0][1] = "8"
        self.change_block(0,wrong)
        self.rejected("tcheck")

    def test_affinity(self):
        def wrong(d):
            client = d["catalog"]["steps"]["place"]
            client["groups"][0]["workers"][0]["backend_cpus"] = [10]
        self.change_block(0,wrong)
        self.rejected("tcheck")

    def test_missing_rotation(self):
        def wrong(d):
            groups = d["catalog"]["steps"]["rotate"]["groups"]
            groups[0]["rotation"] = groups[1]["rotation"]
        self.change_block(1,wrong)
        self.rejected("offsets")
