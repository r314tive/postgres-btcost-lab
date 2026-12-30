"""Inspect the forced index scan after a measured block sequence."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import probe
from check_matches import HERE, SETTINGS, ROUNDS, require, save


def counters(plan,n):
    require(plan["Node Type"]=="Index Scan" and plan["Index Name"]=="acct_ver" and
            plan["Actual Loops"]==plan["Actual Rows"]==1 and plan["Rows Removed by Filter"]==n-1,
            "forced scan or number of matches")
    hit,read,searches = (plan[k] for k in ("Shared Hit Blocks","Shared Read Blocks","Index Searches"))
    require(all(type(x) is int and x>=0 for x in (hit,read,searches)) and searches>0,"counters")
    return dict(searches=searches,hits=hit,reads=read,accesses=hit+read)


def jobs(folder,stage):
    raw = folder/"runs.tar.gz"
    files = json.loads((folder/"files.json").read_bytes())
    require(probe.digest(raw.read_bytes())==files[raw.name],"archive checksum")
    sql = probe.inputs(stage)
    pairs = probe.cells(stage)
    keys = set(product(pairs,probe.BUILDS,(0,1)))
    with TemporaryDirectory() as work:
        root = Path(work)
        probe.records.unpack(raw,root,sql,probe.STAGES)
        for f in sorted((root/"results"/stage).glob("[0-9][0-9][0-9][0-9].json")):
            job = json.loads(f.read_bytes())
            key = job["case"],job["build"],job["rep"]
            require(job["stage"]==stage and key in keys,"stage, table, build or order")
            keys.remove(key)
            yield f.name,job
    require(not keys,"missing jobs")


def rows(folder,setting,stage):
    pairs = probe.cells(stage)
    for name,job in jobs(folder,stage):
        u,n = pairs[job["case"]]
        plan = job["plans"]["hot_force_ver"]["Plan"]
        yield dict(setting=setting,stage=stage,file=name,updates=u,entries=n,
                   build=job["build"],rep=job["rep"],**counters(plan,n))


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    data = [r for s,t in product(SETTINGS,ROUNDS) for r in rows(HERE/s/"samples"/t,s,t)]
    require(len(data)==576,"timed clusters")
    if args.out:
        save(args.out,data)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"after.csv"
            save(fresh,data)
            require(fresh.read_bytes()==(HERE/"after.csv").read_bytes(),"saved counters")
            print("Matched the forced scans on all 576 clusters.")
