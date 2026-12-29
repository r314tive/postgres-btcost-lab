"""Validate a controls directory or all seven rounds, without starting a server."""
from argparse import ArgumentParser
from dataclasses import dataclass
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import re

import workload as w
import machine
from workload import require, digest, records

BINARIES = set(w.SERVERS)|{"workbench","pgbench","libpq","place","rotate"}


@dataclass
class Sample:
    name: str
    host: dict
    bins: dict
    placement: list
    rotation: list
    pgbench: list
    cost: list
    routes: dict


def read(folder):
    key = folder.name
    require(key in w.ROUNDS,"expected check or a numbered directory")
    names = {"machine.json","binaries.json","pgbench.json","wall_ns.json",
             "t"+key+".tar.gz","y"+key+".tar.gz"}
    require({p.name for p in folder.iterdir()}==names|{"files.json"},"missing or additional files")
    for p in folder.iterdir():
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=24*1024**2,p.name)

    def get(name):
        return json.loads((folder/(name+".json")).read_bytes())

    require(get("files")=={n:digest((folder/n).read_bytes()) for n in names},"file digest")
    host,bins,wall = get("machine"),get("binaries"),get("wall_ns")
    machine.validate(host)
    require(set(bins)==BINARIES and len(set(bins.values()))==len(bins) and
            all(re.fullmatch(r"[a-f0-9]{64}",v) for v in bins.values()),"program hashes")
    require(set(wall)=={"t"+key,"y"+key,"pgbench"} and
            all(type(t) is int and t>0 for t in wall.values()),"wall clocks")
    pg = get("pgbench")
    pair = host["cpus"][:2]
    require(len(pg)==2 and [g["server"] for g in pg]==pair and
            [g["other"] for g in pg]==pair[::-1] and [g["reverse"] for g in pg]==[0,1],"pgbench CPUs")
    for run in pg:
        w.pgbench.rates(run)
    require(sum(r["wall_ns"] for g in pg for r in g["rows"])<=wall["pgbench"],"pgbench timer")

    parts,cost,routes = [],[],{}
    for runner,stage,sql in w.parts(key):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            fix = runner.fixture
            records.unpack(folder/(stage+".tar.gz"),path,sql,fix.STAGES)
            rows = list(runner.verify(path,sql,path/"audit"))
            results = path/"results"/stage
            stamps = []
            for item in sorted(results.glob("[0-9][0-9][0-9][0-9].json")):
                job = json.loads(item.read_bytes())
                data = job["catalog"]["steps"][runner.name]
                require(data["cpus"]==host["cpus"],"unexpected client CPUs")
                require(job["binary_sha"]==bins[job["build"]] and job["cli_sha"]==bins["workbench"],
                        "unexpected server or Workbench")
                stamps.append(job["wall_s"])
            count = 8 if key=="check" else 96
            require(len(stamps)==count and len(rows)==runner.per_cluster*count,"cluster count")
            timed = fsum(x["elapsed"] for x in rows)*.00384
            counter = fsum(x["monitor"] for x in rows)*.00384
            total = wall[stage]/1e9
            require(0<timed<fsum(stamps)<=total+.001*count,"stage timers")
            cost.append(dict(stage=stage,clusters=count,blocks=len(rows)*4,calls=len(rows)*3840,
                             timed_s=timed,monitor_s=counter,cluster_s=fsum(stamps),driver_s=total))
            for r in rows:
                if r["arm"]=="B":
                    paths = r["paths"]
                    require(len(set(paths))==1 and paths[0] in "UV","different plans between readers")
                    label = (r["case"],r["build"])
                    require(routes.setdefault(label,paths[0])==paths[0],"plan changed across groups")
            parts.append(rows)
    cases = w.study.CHECK if key=="check" else w.study.CASES
    for case in cases:
        require(routes[case,"kfixed"]==routes[case,"kknown"],"diagnostic plan")
        require(routes[case,"kpool"]==routes[case,"native"]=="U","original plan")
    if key!="check":
        with (w.study.HERE/"tables/paths.csv").open(newline="",encoding="ascii") as f:
            expected = {(row["case"],row["build"]):row["key7_plan"]
                        for row in csv.DictReader(f) if row["build"] in w.BUILDS}
        for c in cases:
            expected[c,"kknown"] = expected[c,"kfixed"]
        require(routes==expected,"different paths from the original workload")
    return Sample(key,host,bins,*parts,pg,cost,routes)


def series(folder):
    require({p.name for p in folder.iterdir()}==set(w.ROUNDS),"need controls and six rounds")
    result = [read(folder/key) for key in w.ROUNDS]
    require(all(s.bins==result[0].bins and s.host==result[0].host for s in result),"changed program or host")
    require(all(s.routes==result[1].routes for s in result[1:]),"changed path across schedules")
    for i,runner in enumerate(w.suites()):
        require(sum(s.cost[i]["calls"] for s in result[1:])==runner.calls,"total calls")
    return result


def display(s):
    print("Operator label",s.host["kind"],"VM or container hints",machine.hints(s.host))
    print("Linux",s.host["kernel"],"CPUs",s.host["cpus"],"idle",s.host["idle"])
    print("Verified",sum(r["calls"] for r in s.cost),"Workbench calls")
    if s.name=="check":
        print("Controls only. Keep them out of the estimates.")
    w.pgbench.display(s.pgbench)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--all",action="store_true")
    args = cli.parse_args()
    require(__debug__,"run without -O")
    for sample in series(args.folder) if args.all else [read(args.folder)]:
        display(sample)
