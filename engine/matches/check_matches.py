"""Check the two batches of index entries and the cost of choosing the path."""
from argparse import ArgumentParser
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import csv
import json

import probe as p
import processor
from probe import require,UPDATES,ENTRIES,HERE,STAGES
from rebuild import save
from estimate import columns,subtract

MIXES = p.w.study.MODES
SETTINGS = ("default","poll")
FIELDS = ("original","live","within","native","against_stock","against_pool","gross",
          "cost","net","control","adjusted","duplicate")
ROUNDS = tuple(STAGES)[1:]


def earlier():
    """Where the two starting differences came from. The old SQL used different ranks."""
    for setting in SETTINGS:
        base = HERE.parent/"hosts/tables"/setting
        with (base/"histories.csv").open(newline="") as f:
            old = {(r["case"],r["round"]):float(r["within"]) for r in csv.DictReader(f) if r["mix"]=="packed"}
        with (base/"paths.csv").open(newline="") as f:
            paths = {r["case"]:r["kfixed"] for r in csv.DictReader(f)}
        require(len(old)==72 and len(paths)==12,"earlier cases")
        for u,low,high,n in ((473,"small","many",103),(715,"middle","broad",52)):
            require(paths[low]==paths[high]=="V","earlier paths")
            def times(case):
                return tuple(old[case,str(i)] for i in range(1,7))
            diff = subtract(times(low),times(high))
            yield dict(setting=setting,updates=u,first=low,last=high,extra=n,drop=fmean(diff),
                       per_entry=fmean(diff)/n,**{f"r{i}":x for i,x in enumerate(diff,1)})


def read_run(root):
    require({d.name for d in root.iterdir()}==set(STAGES),"controls and six schedules required")
    details,stages,receipts = [],[],set()
    setup = None
    for stage in STAGES:
        where = root/stage
        rows,cost,host,bins = p.read(where)
        if setup is None:
            setup = host,bins
        require(setup==(host,bins),"different machine or programs")
        receipts.add(p.digest((where/"runs.tar.gz").read_bytes()))
        cells = list(p.prices(rows,stage))
        cost["predicted"] = int(all(r["predicted"] for r in cells))
        stages.append(cost)
        if stage!="vcheck":
            details.extend(cells)
    require(len(receipts)==7 and len(details)==144,"sample count")
    require(sum(s["calls"] for s in stages[1:])==70778880,"timed calls")
    return details,stages,setup,receipts


def windows(root,setting,stages):
    mode = {"default":"D","poll":"P"}[setting]
    records = root/"windows"
    require({f.name for f in records.iterdir()}=={s+".json" for s in STAGES},"host records")
    for item in stages:
        stage = item["stage"]
        host = json.loads((records/(stage+".json")).read_bytes())
        require(host["mode"]==mode and host["round"]==stage[1:] and host["logical_cpus"]==32,
                "mode or schedule")
        require(host["receipt"]==p.digest((root/"samples"/stage/"files.json").read_bytes()),
                "receipt")
        seq = host["samples"]
        require([r["phase"] for r in seq]==["before","off","login","ready","idle",
                                             "BEGIN "+stage,"END "+stage,"__LAB_DONE__"],"boundaries")
        for r in seq:
            require(all(type(r[k]) is int and r[k]>=0 for k in ("monotonic_ns",*processor.COUNTERS)),"ticks")
        for x,y in zip(seq,seq[1:]):
            require(x["monotonic_ns"]<y["monotonic_ns"] and
                    datetime.fromisoformat(x["utc"])<datetime.fromisoformat(y["utc"]) and
                    all(x[k]<=y[k] for k in processor.COUNTERS),"host clock")
        off,idle,driver = (processor.span(*seq[i:i+2],32) for i in (0,3,5))
        require(off["wall_s"]>=4.9 and off["qemu_s"]==0 and idle["wall_s"]>=5.9,"idle sample")
        require(abs(item["driver_s"]-driver["wall_s"])<max(1,.02*item["driver_s"]),"guest clock")
        item.update(qemu_idle_cpus=idle["qemu_cpus"],qemu_driver_s=driver["qemu_s"],
                    start=seq[0]["utc"],end=seq[-1]["utc"])
        yield (stage,mode),(seq[0],seq[-1])


def sequence(points):
    boots = [points[stage,m] for stage,order in zip(STAGES,("DP",*processor.ORDER),strict=True) for m in order]
    for (_,x),(y,_) in zip(boots,boots[1:]):
        require(x["monotonic_ns"]<y["monotonic_ns"] and
                datetime.fromisoformat(x["utc"])<datetime.fromisoformat(y["utc"]),"boot order")


def effects(data):
    index = {(r["stage"],r["updates"],r["entries"],r["mix"]):r for r in data}
    require(len(index)==len(data) and set(index)==set(product(ROUNDS,UPDATES,ENTRIES,MIXES)),
            "incomplete schedule or repeated cell")
    for u,m,k in product(UPDATES,MIXES,FIELDS):
        values = {str(n):tuple(index[s,u,n,m][k] for s in ROUNDS) for n in ENTRIES}
        low,mid,high = values.values()
        values["drop"] = subtract(low,high)
        values["midpoint"] = tuple(y-(x+z)/2 for x,y,z in zip(low,mid,high,strict=True))
        for label,v in values.items():
            yield (u,m,k,label),v


def series(runs):
    data = {s:dict(effects(rows)) for s,rows in runs.items()}
    for key in next(iter(data.values())):
        u,m,k,label = key
        observations = {s:values[key] for s,values in data.items()}
        if len(observations)==2:
            observations["default-poll"] = subtract(*(observations[s] for s in SETTINGS))
        for setting,v in observations.items():
            yield dict(setting=setting,updates=u,mix=m,measure=k,contrast=label,**columns("us",v),
                       positive=sum(x>0 for x in v),**{f"r{i}":x for i,x in enumerate(v,1)})


def predictions(runs):
    for setting,rows in runs.items():
        changes = dict(effects(rows))
        for u in UPDATES:
            def data(name):
                return changes[u,"packed","within",name]
            drop,mid = (fmean(data(key)) for key in ("drop","midpoint"))
            yield dict(setting=setting,updates=u,drop=drop,midpoint=mid,drop_ok=int(abs(drop-3)<=.75),
                       midpoint_ok=int(abs(mid)<=.5),path_ok=int(all(r["predicted"] for r in rows if r["updates"]==u)))


def analyze(target,local=None):
    points,all_ids,stages,runs = {},set(),[],{}
    for setting in SETTINGS if local is None else ("local",):
        folder = HERE/setting
        rows,cost,(host,bins),ids = read_run(folder/"samples" if local is None else local)
        if local is None:
            ref = HERE.parent/"hosts"/setting/"samples/check"
            require(host==json.loads((ref/"machine.json").read_bytes()),"different guest")
            require(bins==json.loads((ref/"binaries.json").read_bytes()),"different programs")
            points.update(windows(folder,setting,cost))
        else:
            print("Operator label",host["kind"],"idle",host["idle"])
        require(not all_ids.intersection(ids),"repeated sample")
        all_ids.update(ids)
        stages.extend(dict(setting=setting,**d) for d in cost)
        runs[setting] = rows
    if local is None:
        sequence(points)
    results = list(series(runs))
    checks = list(predictions(runs))
    target.mkdir()
    save(target/"stages.csv",stages)
    save(target/"prices.csv",[dict(setting=s,**r) for s,v in runs.items() for r in v])
    save(target/"estimates.csv",results)
    save(target/"predictions.csv",checks)
    if local is None:
        save(target/"previous.csv",list(earlier()))
    for r in checks:
        print(r["setting"],r["updates"],"drop %+.3f, midpoint error %+.3f" % (r["drop"],r["midpoint"]),
              "drop, midpoint and paths",*(bool(r[k+"_ok"]) for k in ("drop","midpoint","path")))


if __name__=="__main__":
    require(__debug__,"run without -O")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,help="write new tables")
    cli.add_argument("--local",type=Path,help="one complete samples folder")
    args = cli.parse_args()
    if args.out:
        analyze(args.out,args.local)
    else:
        require(args.local is None,"use --out with --local")
        with TemporaryDirectory() as work:
            fresh = Path(work)/"tables"
            analyze(fresh)
            def items(root):
                return {p.name:p.read_bytes() for p in root.iterdir()}
            require(items(fresh)==items(HERE/"tables"),"saved tables")
            print("Matched the tables.")
