"""Shared receipt checks for the placement and decision experiments."""
from argparse import ArgumentParser
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import study
import verify as width
import records
import audit_runs
import rebuild
import early
from evidence import require


class Followup:
    # Each client reports four 960-call blocks per observation.
    def __init__(self,fixture,name,client,tables,per_cluster,calls,patches=None):
        self.fixture = fixture
        self.name = name
        self.client = client
        self.tables = tables
        self.per_cluster = per_cluster
        self.calls = calls
        self.patches = patches or {}

    def verify(self,root,sql,out):
        stages = self.fixture.STAGES
        expected = sum(len(files)*stages[s][1]*len(stages[s][2]) for s,files in sql.items())
        require(audit_runs.inspect(root,out)==expected,"cluster count")
        ids = set()
        for stage,files in sql.items():
            schedule = records.queue(root,files,stage,stages,extra_patches=self.patches)
            count = 0
            for i,job in enumerate(schedule["queue"]):
                raw = (root/"results"/stage/f"{i:04d}.json").read_bytes()
                require(0<len(raw)<=2**21,job)
                r = json.loads(raw)
                records.receipt(r,schedule,i,files,extra_rules=self.patches)
                sample = r["catalog"]["steps"][self.name]
                ids.add((tuple(sample["cpus"]),sample["libpq"]))
                part = list(self.client(sample,stage,job))
                require(len(part)==self.per_cluster,job)
                count += len(part)
                yield from part
            print(f"{stage} verified {count//self.per_cluster} clusters, "
                  f"{count*4} blocks, {count*3840} calls")
        require(len(ids)==1,"changed CPU list or libpq")

    def checked(self,lab,sql):
        with TemporaryDirectory() as work:
            root = Path(work)
            width.from_lab(lab,root,sql,self.fixture.STAGES)
            for _ in self.verify(root,sql,root/"audit"):
                pass

    def analyze(self,archive,out,details):
        sql = self.fixture.frozen()
        out.mkdir()
        with TemporaryDirectory() as work:
            root = Path(work)
            records.unpack(archive,root,sql,self.fixture.STAGES)
            audit = root/"audit"
            rows = list(self.verify(root,sql,audit))
            (out/"binaries.json").write_bytes((audit/"binaries.json").read_bytes())
            runs = rebuild.read_audit(audit/"experiment_time.csv")
            if self.name=="place":
                ordered = early.rows(root,sql,self.fixture.POLICIES)
                rebuild.save(out/"order.csv",list(ordered))
                seq = early.sequence(root,sql,self.fixture.POLICIES)
                rebuild.save(out/"sequence.csv",list(seq))
        times = []
        for stage in sql:
            part = [r for r in rows if r["stage"]==stage]
            rec = runs[stage]
            times.append(dict(stage=stage,clusters=len(part)//self.per_cluster,blocks=len(part)*4,
                              calls=len(part)*3840,timed_s=fsum(x["elapsed"] for x in part)*.00384,
                              counters_s=fsum(x["monitor"] for x in part)*.00384,
                              cluster_s=rec["sum_cluster_wall_s"],first=rec["first_workload"],
                              last=rec["last_workload"]))
        rebuild.save(out/"stages.csv",times)
        if details:
            rebuild.save(out/"clusters.csv",rows)
        timed = [x for x in rows if not x["stage"].endswith("check")]
        require(len(timed)*3840==self.calls,"calls")
        for name,table in self.tables(timed):
            rebuild.save(out/(name+".csv"),table)

    def main(self):
        parser = ArgumentParser(description=__doc__)
        parser.add_argument("--stage",choices=list(self.fixture.STAGES))
        parser.add_argument("--lab",type=Path)
        parser.add_argument("--out",type=Path)
        parser.add_argument("--details",action="store_true")
        args = parser.parse_args()
        require(__debug__,"run without -O")
        if args.stage:
            require(args.lab and not args.out and not args.details,"use --stage with --lab")
            self.checked(args.lab,{args.stage:self.fixture.frozen()[args.stage]})
            return
        archive = self.fixture.HERE/"runs.tar.gz"
        if args.out:
            args.out.mkdir()
            if args.lab:
                sql = self.fixture.frozen()
                self.checked(args.lab,sql)
                archive = args.out/archive.name
                records.pack(args.lab,archive,sql,self.fixture.STAGES)
            self.analyze(archive,args.out/"tables",args.details)
            return
        require(not args.lab and not args.details,"supply a new --out directory")
        with TemporaryDirectory() as work:
            tables = Path(work)/"tables"
            self.analyze(archive,tables,False)
            saved = self.fixture.HERE/"tables"
            require({x.name for x in tables.iterdir()}=={x.name for x in saved.iterdir()},"tables")
            for path in tables.iterdir():
                require(path.read_bytes()==(saved/path.name).read_bytes(),path.name)
            prev = json.loads((study.HERE.parent/"rules/repeat/tables/binaries.json").read_bytes())
            builds = json.loads((saved/"binaries.json").read_bytes())
            for b in self.fixture.BUILDS:
                if b not in self.patches:
                    require(builds[b]==prev[b],"server changed")
            print("Matched the tables and the common server binaries")
