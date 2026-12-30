"""Verify the two control boots and the four guest pairs with pgbench."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import csv
import json

import ends as e
from ends import HERE,require

PLACEMENT = {"check":[0,1,2,3],"1":[0,1,2,3],"2":[4,5,6,7],"3":[2,3,4,5],"4":[6,7,0,1]}
FIELDS = ("tps_us","startup_us","cpu_us","min_us","max_us")


def save(path,rows):
    with path.open("x",encoding="ascii",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        for r in rows:
            require(r.keys()==rows[0].keys(),"columns")
            writer.writerow({k:f"{v:.8f}" if isinstance(v,float) else v for k,v in r.items()})


def compare(values):
    for metric in FIELDS:
        for column in (*e.LABELS,"client_gain","server_gain","both_gain","interaction"):
            series = {key:[values[key,i,metric][column] for i in "1234"] for key in "DP"}
            series["D-P"] = [a-b for a,b in zip(series["D"],series["P"],strict=True)]
            for mode,v in series.items():
                yield dict(measure=metric,arrangement=column,setting=mode,mean_us=fmean(v),
                           positive=sum(x>0 for x in v),**{f"pair{i}":x for i,x in enumerate(v,1)})


def verify(src,target):
    pg = e.reader()
    known = HERE.parent.parent/"hosts/portable/generic/check"
    baseline = json.loads((known/"binaries.json").read_bytes())
    version = json.loads((known/"machine.json").read_bytes())["kernel"]
    files = {f"{m}{i}.json" for m in "DP" for i in PLACEMENT}
    require({p.name for p in src.iterdir()}==files,"expected ten boots")
    contexts,readings,groups,totals = set(),[],[],{}
    for name in sorted(files):
        mode,i = name[0],name[1:-5]
        file = src/name
        require(file.is_file() and not file.is_symlink() and 0<file.stat().st_size<256*1024,"receipt")
        data = json.loads(file.read_bytes())
        require(data["programs"]=={k:baseline[k] for k in ("native","pgbench")},"programs")
        require(data["kernel"]==version and data["idle"]==("poll" if mode=="P" else "default"),
                "kernel and idle setting")
        require(data["cpus"]==PLACEMENT[i],"CPU set")
        fingerprint = tuple(r["report"] for run in data["observations"] for r in run["rows"])
        require(fingerprint not in contexts,"duplicate run")
        contexts.add(fingerprint)
        observations = e.check(data,pg)
        readings.extend(dict(boot=mode+i,**r) for r in observations)
        for key in FIELDS:
            for d in (0,1,"both"):
                part = [r for r in observations if d=="both" or r["direction"]==d]
                t = e.summary(part,key)
                groups.append(dict(boot=mode+i,measure=key,direction=d,**t))
                if d=="both" and i!="check":
                    totals[mode,i,key] = t
    require(len(readings)==720 and len(totals)==40,"pgbench counts")
    paired = list(compare(totals))
    target.mkdir()
    save(target/"starts.csv",readings)
    save(target/"boots.csv",groups)
    save(target/"pairs.csv",paired)
    print("576 measured pgbench starts, 5,760,000 transactions and 768 loops. Two controls separate.")
    for t in paired:
        if t["measure"]=="tps_us" and t["arrangement"] in ("client_gain","server_gain","interaction"):
            print(t["arrangement"],t["setting"],round(t["mean_us"],3),t["positive"],"positive")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    if args.out:
        verify(HERE/"samples",args.out)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"tables"
            verify(HERE/"samples",fresh)
            def items(root):
                return {p.name:p.read_bytes() for p in root.iterdir()}
            require(items(fresh)==items(HERE/"tables"),"saved tables")
            print("Matched the tables.")
