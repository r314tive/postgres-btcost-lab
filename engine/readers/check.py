"""Verify the workload, client connections, paths, barriers and elapsed time."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import csv
import hashlib
import json

import prepare as p
import records
import audit_runs
from evidence import require, route
from phases import save

ROOT = p.HERE
ARCHIVE = ROOT/"runs.tar.gz"
SOURCE = p.client_hash()


def expected(mode, pair):
    if mode == "one":
        return [p.N * int(w == pair) for w in range(4)]
    return [{"only8":0, "even":p.N//4, "only7":p.N}[mode]]*4


def client(data, build, label):
    require(data["n"] == p.N and data["source"] == SOURCE, label)
    require(data["libpq"] >= 190000, label)
    connections = data["sessions"]
    pids = {r["pid"] for r in connections}
    require(len(connections)==len(pids)==16 and min(pids)>0, "connection count")
    paths = []
    for c in connections:
        require(c["counts"] == [[[8,5],[8,5]], [[8+4*p.N,5]]*2], label)
        a,b = [v[0]["Plan"] for v in c["plans"]]
        for plan in (a,b):
            require(plan["Actual Loops"] == plan["Actual Rows"] == 1, label)
        require("Route" not in a and route(a)=="U", label)
        require(("Route" in b) == (build in records.patches.PARENTS), label)
        paths.append(route(b))
    require(len(data["blocks"])==4*len(p.ORDER), label)
    for i, block in enumerate(data["blocks"]):
        j = i//4
        m,arm,first,wall,*workers = block
        require((m,arm,first)==((j+i%4)%4,p.ORDER[j],i%4), label)
        mode = p.MODES[m]
        require([w[0] for w in workers]==expected(mode,j//2), label)
        require(isinstance(wall,int) and 0 < wall < 135*10**9, label)
        for k,start,finish in workers:
            require(isinstance(start,int) and isinstance(finish,int) and
                    0<=start<finish<=wall, "outside parent timer")
        start = [w[1] for w in workers]
        stop = [w[2] for w in workers]
        durations = [v-u for u,v in zip(start,stop)]
        common = max(0,min(stop)-max(start))
        yield dict(mode=mode,arm=arm,pair=j//2,first=first,
                   paths="".join(paths[4*w+m] for w in range(4)),
                   wall_ns=wall,elapsed_us=wall/(4000*p.N),
                   worker_us=mean(durations)/(1000*p.N),last_us=max(durations)/(1000*p.N),
                   start_spread_us=(max(start)-min(start))/1000,
                   overlap_pct=100*common/wall,
                   signals_us=(min(start)+wall-max(stop))/1000)


def verify_sql(folder, sql, dest):
    for stage,files in sql.items():
        require({f.name:f.read_bytes() for f in (folder/stage).glob("*.sql")}==files,stage)
        actual = set(f.name for f in (folder/"results"/stage).iterdir())
        expected = {name.split("/")[2] for name in records.names(sql,p.STAGES)
                    if name.startswith(f"results/{stage}/")}
        require(actual == expected, "missing or extra record for "+stage)
    records.pack(folder,dest,sql,p.STAGES)


def verify_run(folder,sql,out):
    expected_count = sum(len(files)*len(p.BUILDS)*p.STAGES[k][1] for k,files in sql.items())
    require(audit_runs.inspect(folder,out)==expected_count,"cluster count")
    all_blocks = []
    times = []
    for stage,files in sql.items():
        schedule = records.queue(folder,files,stage,p.STAGES)
        begin = len(all_blocks)
        for i,job in enumerate(schedule["queue"]):
            filename = folder/"results"/stage/f"{i:04d}.json"
            row = json.loads(filename.read_bytes())
            records.receipt(row,schedule,i,files)
            case,_,build,rep = job
            sample = row["catalog"]["steps"]["readers"]
            for block in client(sample,build,job):
                all_blocks.append(dict(stage=stage,case=case,build=build,rep=rep,**block))
        blocks = all_blocks[begin:]
        n = len(schedule["queue"])
        require(len(blocks)==32*n,stage)
        times.append(dict(stage=stage,clusters=n,sessions=n*16,blocks=len(blocks),
                          timed_calls=4*p.N*len(blocks),
                          timed_seconds=sum(b["wall_ns"] for b in blocks)/10**9))
    save(out,"timed-calls.csv",times)
    save(out,"blocks.csv",all_blocks)
    return all_blocks


def analyze(archive,sql,dest,*,controls=False):
    out = dest/"tables"
    out.mkdir()
    with TemporaryDirectory() as td:
        folder = Path(td)
        records.unpack(archive,folder,sql,p.STAGES)
        blocks = verify_run(folder,sql,out)
    checks = [b for b in blocks if b["stage"]=="ctest"]
    require(len(checks)==320,"control count")
    print("Verified 10 control clusters and",len(checks),"blocks")
    if controls:
        return
    import reader_stats
    timed = [b for b in blocks if b["stage"] in p.TIMED]
    require(len(timed)==11520,"block count")
    reader_stats.run(timed,out)
    print("Verified 360 timed clusters, 11,520 blocks and 11,059,200 calls")


def compare(dest, saved):
    expected = saved/"tables"
    actual = dest/"tables"
    require({x.name for x in expected.iterdir()}=={x.name for x in actual.iterdir()},"table list")
    for x in expected.iterdir():
        require(x.read_bytes()==(actual/x.name).read_bytes(), x.name)
    require((dest/"results.md").read_bytes()==(saved/"results.md").read_bytes(),"report")
    builds = p.RULES/"repeat/tables/binaries.json"
    require((actual/"binaries.json").read_bytes()==builds.read_bytes(),"different server builds")
    print("Matched the tables, report and five servers from the single-reader repeat")


def times(folder):
    with (folder/"tables/experiment_time.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    return min(r["first_workload"] for r in rows),max(r["last_workload"] for r in rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path,nargs="?")
    parser.add_argument("--lab",type=Path)
    parser.add_argument("--controls",type=Path)
    parser.add_argument("--archive",type=Path)
    args = parser.parse_args()
    require(__debug__,"run without -O")
    sql = p.frozen()
    if args.controls:
        require(not (args.lab or args.destination or args.archive),"controls only")
        sql = {"ctest":sql["ctest"]}
        with TemporaryDirectory() as td:
            out = Path(td)
            archive = out/"runs.tar.gz"
            verify_sql(args.controls,sql,archive)
            analyze(archive,sql,out,controls=True)
        return
    require(not (args.lab and args.archive),"one input at a time")
    archive = args.archive or ARCHIVE
    if args.destination is not None:
        dest = args.destination
        dest.mkdir(parents=True)
        if args.lab:
            archive = dest/"runs.tar.gz"
            verify_sql(args.lab,sql,archive)
        analyze(archive,sql,dest)
        print("Archive SHA-256",hashlib.sha256(archive.read_bytes()).hexdigest())
        return

    require(not args.lab and not args.archive,"specify a destination")
    _,end = times(p.RULES/"repeat")
    for saved in (ROOT,ROOT/"repeat"):
        archive = saved/"runs.tar.gz"
        with TemporaryDirectory() as td:
            analyze(archive,sql,Path(td))
            compare(Path(td),saved)
        start,finish = times(saved)
        require(start>end,"overlapping runs")
        end = finish
        print("Archive SHA-256",hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
