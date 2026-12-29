"""Recompute the scaling tables from receipts, or seal a fresh run."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json

import study
import contrasts
import triples
import early
import score
import records
import verify
from evidence import digest, require

HERE = study.HERE
SETS = dict(verify.archive_sets())


def save(path,rows):
    def value(x):
        return f"{x:.8f}" if isinstance(x,float) else x
    with path.open("x",encoding="utf-8",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(rows[0].keys())
        for row in rows:
            require(tuple(row)==tuple(rows[0]),"changed columns")
            writer.writerow(map(value,row.values()))


def read_audit(path):
    with path.open(encoding="utf-8",newline="") as f:
        return {r["stage"]:r for r in csv.DictReader(f)}


def stage_times(rows,audit):
    by_stage = defaultdict(list)
    for r in rows:
        by_stage[r["stage"]].append(r)
    for s,seq in by_stage.items():
        jobs,blocks,calls = verify.TIMED[s]
        require(len(seq)*4==blocks and sum(x["calls"] for x in seq)*4==calls,s)
        source = audit[s]
        def seconds(k):
            return fsum(x.get(k,0)*x["calls"]*4 for x in seq)/1e6
        yield dict(stage=s,control=int(s in study.CONTROLS),clusters=jobs,blocks=blocks,
                   calls=calls,timed_s=seconds("elapsed"),counters_s=seconds("monitor"),
                   cluster_s=source["sum_cluster_wall_s"],first=source["first_workload"],
                   last=source["last_workload"])


def paths(folder):
    """Count EXPLAINs on B before the warmed blocks. No timed calls here."""
    groups = Counter()
    for stage in study.TIMED:
        if stage.startswith("s"):
            continue
        for file in sorted((folder/"results"/stage).glob("[0-9][0-9][0-9][0-9].json")):
            r = json.loads(file.read_bytes())
            for g in r["catalog"]["steps"]["scale"]["groups"]:
                for w in g["workers"]:
                    for session in w["sessions"]:
                        p = session["plans"][1][0]["Plan"]
                        key = (r["case"],r["build"],p.get("Route","U"),
                               p.get("Decision","original"))
                        groups[key] += 1
    for (case,build,index,why),count in sorted(groups.items()):
        yield dict(case=case,build=build,key7_plan=index,decision=why,plans=count)


def write_tables(folder,out,sql,*,details=False):
    out.mkdir()
    with TemporaryDirectory() as work:
        audit = Path(work)
        rows = list(verify.verify(folder,sql,audit))
        (out/"binaries.json").write_bytes((audit/"binaries.json").read_bytes())
        times = list(stage_times(rows,read_audit(audit/"experiment_time.csv")))
    save(out/"stages.csv",times)
    save(out/"paths.csv",list(paths(folder)))
    save(out/"order.csv",list(early.rows(folder,sql)))
    save(out/"sequence.csv",list(early.sequence(folder,sql)))
    if details:
        cols = ("stage","case","build","rep","slot","policy","n","calls","mode",
                "arm","paths")+verify.CLOCKS+verify.STATS+verify.EXTRA
        save(out/"clusters.csv",[{k:x.get(k) for k in cols} for x in rows])
    timed = [x for x in rows if x["stage"] in study.TIMED]
    for name,table in score.tables(timed):
        save(out/(name+".csv"),table)
    cells = contrasts.partition(timed)
    save(out/"triples.csv",list(triples.run(cells)))
    for name,table in contrasts.tables(cells):
        save(out/(name+".csv"),table)
        print(name,len(table))


def pack(lab,archive,sql):
    verify.exact_files(lab,sql)
    with TemporaryDirectory() as work:
        root = Path(work)
        verify.from_lab(lab,root,sql)
        for _ in verify.verify(root,sql,root/"audit"):
            pass
    records.pack(lab,archive,sql,study.STAGES)
    print(archive.name,digest(archive.read_bytes()))


def rebuild(src,out,lab=None,details=False):
    files = study.frozen()
    with TemporaryDirectory() as work:
        root = Path(work)
        if lab:
            src.mkdir()
        hashes = []
        for name,stages in SETS.items():
            subset = {s:files[s] for s in stages}
            p = src/(name+".tar.gz")
            if lab:
                pack(lab,p,subset)
            hashes.append(digest(p.read_bytes())+"  "+p.name)
            records.unpack(p,root,subset,study.STAGES)
        manifest = ("\n".join(hashes)+"\n").encode()
        if lab:
            (src/"SHA256SUMS").write_bytes(manifest)
        else:
            require((src/"SHA256SUMS").read_bytes()==manifest,"archive checksums")
        write_tables(root,out,files,details=details)


def compare(tables):
    saved = HERE/"tables"
    require({p.name for p in saved.iterdir()}=={p.name for p in tables.iterdir()},"table list")
    for p in tables.iterdir():
        require(p.read_bytes()==(saved/p.name).read_bytes(),p.name)
    prior = HERE.parent/"rules/repeat/tables/binaries.json"
    require((tables/"binaries.json").read_bytes()==prior.read_bytes(),"different server builds")
    print("Matched the tables and the five servers from the single-reader repeat")


def check_archive(name,folder):
    files = study.frozen()
    subset = {s:files[s] for s in SETS[name]}
    p = folder/(name+".tar.gz")
    with TemporaryDirectory() as work:
        root = Path(work)
        records.unpack(p,root,subset,study.STAGES)
        for _ in verify.verify(root,subset,root/"audit"):
            pass
    print(p.name,digest(p.read_bytes()))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--lab",type=Path,help="lab folder from run.sh")
    parser.add_argument("--out",type=Path,help="new output folder")
    parser.add_argument("--runs",type=Path,help="alternative runs folder")
    parser.add_argument("--details",action="store_true",help="also write the per-cluster means")
    parser.add_argument("--pack",choices=list(SETS),help="verify and pack just one set")
    parser.add_argument("--check",choices=list(SETS),help="check one archived set")
    args = parser.parse_args()
    require(__debug__,"run without -O")
    if args.check:
        require(not (args.pack or args.lab or args.out or args.details),"use --check with --runs")
        check_archive(args.check,args.runs or HERE/"runs")
        return
    if args.pack:
        require(args.lab and args.out and not args.runs and not args.details,
                "--pack needs --lab and --out")
        files = study.frozen()
        args.out.mkdir(exist_ok=True)
        pack(args.lab,args.out/(args.pack+".tar.gz"),{s:files[s] for s in SETS[args.pack]})
        return
    if args.out:
        require(not (args.lab and args.runs),"choose a source")
        args.out.mkdir()
        src = args.out/"runs" if args.lab else args.runs or HERE/"runs"
        rebuild(src,args.out/"tables",args.lab,args.details)
    else:
        require(not (args.lab or args.details),"supply a new --out directory")
        with TemporaryDirectory() as work:
            tables = Path(work)/"tables"
            rebuild(args.runs or HERE/"runs",tables)
            compare(tables)


if __name__=="__main__":
    main()
