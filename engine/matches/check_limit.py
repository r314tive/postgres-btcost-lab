"""Recheck the ANALYZE lists, paid timings and planner predictions."""
from argparse import ArgumentParser
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import json

import analyze_column as m
from analyze_column import COUNTS, UPDATES, STAGES, STATS, CONTROL, require, digest
from estimate import columns, subtract
from rebuild import save
import processor

HERE = m.HERE/"limit"
MIXES = m.w.study.MODES
SETTINGS = ("default","poll")
ROUNDS = tuple(STAGES)[1:]
FIELDS = ("original","live","within","native","against_stock","against_pool","gross",
          "cost","net","control","duplicate","analyze","paid_live","paid_within")


def read_run(root):
    require({d.name for d in root.iterdir()}==set(STAGES),"controls and six schedules required")
    rows,plans,stages,receipts = [],[],[],set()
    setup = None
    for stage in STAGES:
        where = root/stage
        cells,counts,cost,host,bins = m.read(where)
        if setup is None:
            setup = host,bins
        require(setup==(host,bins),"different machine or programs")
        receipts.add(digest((where/"runs.tar.gz").read_bytes()))
        stages.append(cost)
        plans.extend(counts)
        if stage!=CONTROL:
            rows.extend(cells)
    require(len(receipts)==7 and len(rows)==384 and len(plans)==784,"sample count")
    require(sum(s["calls"] for s in stages[1:])==188743680,"timed calls")
    return rows,plans,stages,setup,receipts


def windows(root,setting,stages):
    mode = {"default":"D","poll":"P"}[setting]
    records = root/"windows"
    require({f.name for f in records.iterdir()}=={s+".json" for s in STAGES},"host records")
    for item in stages:
        stage = item["stage"]
        host = json.loads((records/(stage+".json")).read_bytes())
        require(host["mode"]==mode and host["round"]==stage[1:] and host["logical_cpus"]==32,
                "mode or schedule")
        require(host["receipt"]==digest((root/"samples"/stage/"files.json").read_bytes()),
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


def effects(rows):
    index = {(r["stage"],r["updates"],r["entries"],r["stats"],r["mix"]):r for r in rows}
    keys = {(stage,u,n,s,t) for stage,u,s,t in product(ROUNDS,UPDATES,STATS,MIXES) for n in COUNTS[u]}
    require(len(index)==len(rows) and set(index)==keys,"missing or duplicate time")
    for u,t,k in product(UPDATES,MIXES,FIELDS):
        change = {}
        for n in COUNTS[u]:
            v = {s:tuple(index[stage,u,n,s,t][k] for stage in ROUNDS) for s in STATS}
            change[n] = subtract(v["with"],v["without"])
            v["with-without"] = change[n]
            for label,x in v.items():
                yield (u,t,k,n,label),x
        low,high = COUNTS[u][:2]
        yield (u,t,k,high,"step"),subtract(change[high],change[low])


def series(runs):
    data = {s:dict(effects(rows)) for s,rows in runs.items()}
    for key in next(iter(data.values())):
        u,t,k,n,label = key
        observations = {s:values[key] for s,values in data.items()}
        if len(observations)==2:
            observations["default-poll"] = subtract(*(observations[s] for s in SETTINGS))
        for setting,v in observations.items():
            yield dict(setting=setting,updates=u,mix=t,measure=k,entries=n,contrast=label,
                       **columns("us",v),positive=sum(x>0 for x in v),
                       **{f"r{i}":x for i,x in enumerate(v,1)})


def predict(runs,plans):
    for setting,rows in runs.items():
        changes = dict(effects(rows))
        for u in UPDATES:
            low,high = COUNTS[u][:2]
            def avg(key,n=high,label="with-without"):
                return fmean(changes[u,"packed",key,n,label])
            subset = [r for r in plans if r["setting"]==setting and r["stage"]!=CONTROL and r["updates"]==u]
            require(len(subset)==384,"prediction count")
            saving = avg("within")
            charge = avg("analyze")
            require(abs(saving-charge-avg("paid_within"))<1e-8,"setup cost")
            require(abs(saving-avg("within",low)-avg("within",high,"step"))<1e-8,"change in saving")
            yield dict(setting=setting,updates=u,first_skip=high,control=avg("within",low),
                       saving=saving,step=avg("within",high,"step"),extra_analyze=charge,
                       paid_saving=avg("paid_within"),live_reduction=-avg("live"),
                       paid_reduction=-avg("paid_live"),faster=int(saving>0),
                       page_misses=sum(1-r["expected_pages"] for r in subset),
                       trace_misses=sum(1-r["estimate_agrees"] for r in subset),
                       decision_misses=sum(1-r["predicted"] for r in subset))


def analyze(target,local=None):
    points,all_ids,stages,runs,plans = {},set(),[],{},[]
    for setting in SETTINGS if local is None else ("local",):
        folder = HERE/setting
        rows,counts,cost,(host,bins),ids = read_run(folder/"samples" if local is None else local)
        if local is None:
            ref = m.HERE.parent/"hosts"/setting/"samples/check"
            require(host==json.loads((ref/"machine.json").read_bytes()),"different guest")
            require(bins==json.loads((ref/"binaries.json").read_bytes()),"different programs")
            points.update(windows(folder,setting,cost))
        else:
            print("Operator label",host["kind"],"idle",host["idle"])
        require(not all_ids.intersection(ids),"repeated sample")
        all_ids.update(ids)
        stages.extend(dict(setting=setting,**d) for d in cost)
        plans.extend(dict(setting=setting,**d) for d in counts)
        runs[setting] = rows
    if local is None:
        sequence(points)
    results = list(series(runs))
    checks = list(predict(runs,plans))
    target.mkdir()
    save(target/"stages.csv",stages)
    save(target/"plans.csv",plans)
    save(target/"prices.csv",[dict(setting=s,**r) for s,v in runs.items() for r in v])
    save(target/"estimates.csv",results)
    save(target/"predictions.csv",checks)
    for r in checks:
        print(r["setting"],r["updates"],"first predicted skip",r["first_skip"],
              "change in saving %+.3f, with ANALYZE %+.3f" % (r["saving"],r["paid_saving"]),
              "page, veto and path misses",r["page_misses"],r["trace_misses"],r["decision_misses"])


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
