"""Recheck the call timings and the allowed processors of this guest's QEMU threads."""
from argparse import ArgumentParser
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import core_masks as m
from core_masks import require, HERE, SETTINGS

PARENT = HERE.parent
sys.path.insert(0,str(PARENT))
import check_matches as v
from check_matches import ROUNDS, MIXES, save, columns, subtract
from pace import pace
from probe import digest


def read(path):
    return json.loads(path.read_bytes())


def check_image(meta):
    old = read(HERE.parents[1]/"affinity/image.json")
    require(meta["qemu"]==old["qemu"] and meta["layout"]==m.expected(),"host")
    require(meta["guest"]["data"]=="9186a5f6810202f3cc9f07d4b517a733c449b211a538656ee4b9a84ccf952fd4",
            "same guest disk")
    names = ("core_masks.py","assign.py","plan.md","../../affinity/win_threads.py",
             "../../affinity/labels.py")
    require(meta["host_code"]=={k:digest((HERE/k).read_bytes()) for k in names},"host programs")
    src = ("workload.py","machine.py","run.py","readback.py","../matches/probe.py")
    root = HERE.parents[1]/"hosts"
    require(meta["guest"]["source"]=={k:digest((root/k).read_bytes()) for k in src},"guest programs")


def check_order(times):
    require(set(times)==set(m.order()),"all boots")
    for (a,b),(c,d) in zip(m.order(),list(m.order())[1:]):
        x,y = times[a,b][1],times[c,d][0]
        require(x["monotonic_ns"]<y["monotonic_ns"] and
                datetime.fromisoformat(x["utc"])<datetime.fromisoformat(y["utc"]),"boot order")


def clocks(folder,setting,stages):
    idle = "default" if setting[0]=="D" else "poll"
    for (name,_),ends in v.windows(folder,idle,stages):
        host = read(folder/"windows"/(name+".json"))
        samples = host["points"]
        stage = name[1:]
        require(host["setting"]==setting and m.check_points(samples,setting,stage),"setting")
        item = next(r for r in stages if r["stage"]==name)
        a,b = samples[3:5]
        wall = (b["at_ns"]-a["at_ns"])*1e-9
        require(abs(wall-item["driver_s"])<max(1,.02*wall),"thread observation times")
        cpu = (sum(b["threads_100ns"])-sum(a["threads_100ns"]))*1e-7
        require(0<cpu<=item["qemu_driver_s"]+.6,"QEMU CPU clock")
        item.update(vcpu_s=cpu,processors=" ".join(map(str,m.numbers(setting,stage))))
        yield (stage,setting),ends


def summarize(data,finish):
    output = {}
    counts = {(u,n) for u,n in product(v.UPDATES,v.ENTRIES)}
    for setting,stage,mix in product(SETTINGS,ROUNDS,MIXES):
        rows = [r for r in data if (r["setting"],r["stage"],r["mix"])==(setting,stage,mix)]
        require(len(rows)==6 and {(r["updates"],r["entries"]) for r in rows}==counts,"six tables")
        item = {k:fmean(r[k] for r in rows) for k in v.FIELDS}
        require(abs(item["native"]-item["live"]-item["against_stock"])<1e-8 and
                abs(item["gross"]-item["cost"]-item["net"])<1e-8,"decision cost")
        if mix=="packed":
            for build,key in (("native","native"),("kfixed","live")):
                r, = [r for r in finish if (r["setting"],r["stage"],r["build"])==(setting,stage,build)]
                require(abs(r["elapsed"]-item[key])<1e-8,"Packed clock")
                for k in ("mean_end","gap","cpu_7","queue_7","cpu_8","end_7"):
                    item[key+"_"+k] = r[k]
                item[key+"_last_pct"] = 100*r["last"]/r["blocks"]
        output[setting,stage,mix] = item
    return output


def effects(observations):
    for mix in MIXES:
        fields = observations["D6","v1",mix].keys()
        for k in fields:
            levels = {s:tuple(observations[s,t,mix][k] for t in ROUNDS) for s in SETTINGS}
            unit = "percent" if k.endswith("_pct") else "us"
            for name,seq in levels.items():
                yield mix,k,name,unit,seq
            for op in ("difference","relative"):
                if op=="relative" and k not in ("native","live"):
                    continue
                delta = {}
                for idle in "DP":
                    small,large = levels[idle+"3"],levels[idle+"6"]
                    if op=="difference":
                        delta[idle] = subtract(small,large)
                        change = "points" if unit=="percent" else unit
                    else:
                        require(min(large)>0,"positive base")
                        delta[idle] = tuple(100*(a/b-1) for a,b in zip(small,large,strict=True))
                        change = "percent"
                    yield mix,k,idle+"_"+op,change,delta[idle]
                yield (mix,k,"P-D_"+op,"points" if change=="percent" else change,
                       subtract(delta["P"],delta["D"]))


def series(observations):
    for mix,k,comparison,unit,seq in effects(observations):
        yield dict(mix=mix,measure=k,contrast=comparison,unit=unit,**columns("value",seq),
                   positive=sum(x>0 for x in seq),**{f"r{i}":x for i,x in enumerate(seq,1)})


def shares(observations):
    """After looking at the times, express the saving as a fraction of Stock."""
    for mix in MIXES:
        levels = {}
        for setting in SETTINGS:
            rows = [observations[setting,t,mix] for t in ROUNDS]
            require(all(r["native"]>0 and r["live"]>0 for r in rows),"positive times")
            levels[setting] = tuple(100*(1-r["live"]/r["native"]) for r in rows)
        for idle in "DP":
            levels[idle+"_difference"] = subtract(levels[idle+"3"],levels[idle+"6"])
        for name,seq in levels.items():
            yield dict(mix=mix,contrast=name,unit="percent" if name in SETTINGS else "points",
                       **columns("value",seq),positive=sum(x>0 for x in seq),
                       **{f"r{i}":x for i,x in enumerate(seq,1)})


def analyze(target):
    check_image(read(HERE/"image.json"))
    all_ids,all_times,stages,data,finish = set(),{},[],[],[]
    for setting in SETTINGS:
        base = HERE/setting.lower()
        idle = "default" if setting[0]=="D" else "poll"
        rows,cost,(host,bins),ids = v.read_run(base/"samples")
        ref = PARENT/idle/"samples/vcheck"
        require(host==read(ref/"machine.json") and bins==read(ref/"binaries.json"),"same programs")
        require(not all_ids.intersection(ids),"repeated sample")
        all_ids.update(ids)
        all_times.update(clocks(base,setting,cost))
        stages.extend(dict(setting=setting,**d) for d in cost)
        data.extend(dict(setting=setting,**r) for r in rows)
        for t in ROUNDS:
            finish.extend(dict(setting=setting,**r) for r in pace(base/"samples"/t,t))
    check_order(all_times)
    require(len(all_ids)==28 and len(data)==576 and len(finish)==96,"all records")
    require(sum(s["calls"] for s in stages if s["stage"]!="vcheck")==283115520,"measured calls")
    observations = summarize(data,finish)
    estimates = list(series(observations))
    target.mkdir()
    for name,items in (("stages",stages),("prices",data),("pace",finish),("estimates",estimates)):
        save(target/(name+".csv"),items)
    save(target/"share.csv",list(shares(observations)))
    print("Unexpected plan or count on",sum(1-s["predicted"] for s in stages),"boots")
    for r in estimates:
        if r["mix"]=="packed" and r["measure"] in ("native","against_stock") and (
                r["contrast"].endswith("relative") or r["contrast"]=="P_difference"):
            print(r["measure"],r["contrast"],"%+.3f"%r["value"],r["unit"],r["positive"],"positive")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    if args.out:
        analyze(args.out)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"tables"
            analyze(fresh)
            def items(root):
                return {p.name:p.read_bytes() for p in root.iterdir()}
            require(items(fresh)==items(HERE/"tables"),"saved tables")
            print("Matched the tables.")
