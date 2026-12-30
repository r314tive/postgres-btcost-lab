"""Time to the last reply and scheduler counters for the reader of key 7 on Packed."""
from argparse import ArgumentParser
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import csv

from after import jobs, require, save, HERE, SETTINGS, ROUNDS
from probe import BUILDS


def one(block):
    mix,arm,_,hot,_,wall,_,*workers = block
    require(mix==1 and arm in (1,3) and len(workers)==4 and 0<=hot<4,"Packed, B or D")
    require([w[0] for w in workers]==[240 if i==hot else 0 for i in range(4)],"calls on key 7")
    require(all(0<=start<end<=wall and cpu>0 and queue>=0 and slots>0
                for _,start,end,cpu,queue,slots in workers),"reader counters")
    times = [w[2] for w in workers]
    _,start,end,cpu,queue,_ = workers[hot]
    return dict(elapsed=wall/960000,mean_end=fmean(times)/960000,
                gap=(wall-fmean(times))/960000,last=int(end==max(times)),
                start_7=start/240000,end_7=end/240000,cpu_7=cpu/240000,queue_7=queue/240000,
                cpu_8=fmean(w[3] for i,w in enumerate(workers) if i!=hot)/240000)


def pace(folder,stage):
    values = defaultdict(list)
    for _,job in jobs(folder,stage):
        blocks = [one(b) for g in job["catalog"]["steps"]["rotate"]["groups"]
                  for b in g["blocks"] if b[0]==1 and b[1] in (1,3)]
        require(len(blocks)==32,"Packed blocks")
        values[job["build"]].extend(blocks)
    require(set(values)==set(BUILDS),"builds")
    for name in BUILDS:
        group = values[name]
        require(len(group)==384,"blocks per build")
        avg = {k:fmean(r[k] for r in group) for k in group[0] if k!="last"}
        require(abs(avg["elapsed"]-avg["mean_end"]-avg["gap"])<1e-8,"finish times")
        yield dict(stage=stage,build=name,blocks=len(group),last=sum(r["last"] for r in group),**avg)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    data = [dict(setting=s,**r) for s,t in product(SETTINGS,ROUNDS)
            for r in pace(HERE/s/"samples"/t,t)]
    with (HERE/"tables/prices.csv").open(newline="") as f:
        prices = [r for r in csv.DictReader(f) if r["mix"]=="packed"]
    for r in data:
        if r["build"] in ("native","kfixed"):
            k = "native" if r["build"]=="native" else "live"
            v = [float(p[k]) for p in prices if (p["setting"],p["stage"])==(r["setting"],r["stage"])]
            require(len(v)==6 and abs(fmean(v)-r["elapsed"])<1e-8,"elapsed time")
    if args.out:
        save(args.out,data)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"pace.csv"
            save(fresh,data)
            require(fresh.read_bytes()==(HERE/"pace.csv").read_bytes(),"saved times")
            print("Matched the last replies and backend counters on",sum(x["blocks"] for x in data),"blocks.")


if __name__=="__main__":
    main()
