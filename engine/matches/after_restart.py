"""Verify the interrupted pair and the complete pairs. See limit/interruption."""
from argparse import ArgumentParser
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import fmean
from tempfile import TemporaryDirectory

import check_limit as c
from check_limit import HERE, CONTROL, SETTINGS, m, processor, require, save, digest

GAP = HERE/"interruption"


def read(path):
    return json.loads(path.read_bytes())


def ordered(x,y,same_boot=True):
    require(datetime.fromisoformat(x["utc"])<datetime.fromisoformat(y["utc"]),"UTC order")
    if same_boot:
        require(x["monotonic_ns"]<y["monotonic_ns"],"boot order")
    else:
        require(x["monotonic_ns"]>y["monotonic_ns"] and x["kernel"]>y["kernel"],
                "missing host restart")


def span(seq,stage,partial=False):
    phases = ["before","off","login","ready","idle","BEGIN "+stage]
    if not partial:
        phases += ["END "+stage,"__LAB_DONE__"]
    require([x["phase"] for x in seq]==phases,"boot boundaries")
    for x in seq:
        require(all(type(x[k]) is int and x[k]>=0 for k in ("monotonic_ns",*processor.COUNTERS)),
                "counter")
    for x,y in zip(seq,seq[1:]):
        ordered(x,y)
        require(all(x[k]<=y[k] for k in processor.COUNTERS),"counter went back")
    off,idle = [processor.span(*seq[i:i+2],32) for i in (0,3)]
    require(off["wall_s"]>=4.9 and off["qemu_s"]==0 and idle["wall_s"]>=5.9,"idle sample")
    return seq[0],seq[-1]


def stopped(record):
    require(record["idle"]=="default" and record["stage"]=="j6" and
            record["archive_bytes"]==0 and record["archive_sha256"]==digest(b""),
            "unexpected archive")
    log = record["progress"]
    require(len(log)==20 and all(re.fullmatch(
        fr"j6 {i} 128 u\d+v\d+(with|without) pinned-live (native|kknown|kpool|kfixed) [01] \d+ \d+",
        line) for i,line in enumerate(log,1)),"progress log")
    return span(record["samples"],"j6",partial=True)


def extra(folder,setting,stage,setup,seen):
    sample = folder/"samples"/stage
    require(list((folder/"samples").iterdir())==[sample],"extra samples")
    rows,plans,t,host,bins = m.read(sample)
    require((host,bins)==setup,"changed build or guest")
    token = digest((sample/"runs.tar.gz").read_bytes())
    require(token not in seen,"duplicate run")
    seen.add(token)
    w = folder/"windows"/(stage+".json")
    require(list(w.parent.iterdir())==[w],"extra host records")
    event = read(w)
    require(event["mode"]==setting[0].upper() and event["round"]==stage[1:] and
            event["logical_cpus"]==32 and
            event["receipt"]==digest((sample/"files.json").read_bytes()),"extra receipt")
    seq = event["samples"]
    points = span(seq,stage)
    wall = processor.span(seq[5],seq[6],32)["wall_s"]
    require(abs(wall-t["driver_s"])<max(1,.02*wall),"driver clock")
    require(t["calls"]==(3932160 if stage==CONTROL else 31457280),"extra calls")
    print(setting,stage,t["clusters"],"separate clusters,",
          sum(1-r["predicted"] for r in plans),"path misses")
    return points,rows


def sequence(points,first,broken,controls):
    previous = [points[stage,mode] for stage,order in
                zip((CONTROL,*c.ROUNDS[:5]),("DP",*processor.ORDER[:5]),strict=True)
                for mode in order]+[first,broken]
    later = [*controls,points["j6","P"],points["j6","D"]]
    require(len(previous)==14 and len(later)==4 and processor.ORDER[-1]=="PD","runs")
    for seq in (previous,later):
        for (_,x),(y,_) in zip(seq,seq[1:]):
            ordered(x,y)
    ordered(broken[1],later[0][0],same_boot=False)


def sensitivity(runs,first_poll):
    """Use only the original five pairs, or either Poll boot for the last schedule."""
    before = [r for r in runs["poll"] if r["stage"]!="j6"]
    versions = [("default",runs["default"],5),("poll",runs["poll"],5),
                ("default",runs["default"],6),("poll",runs["poll"],6),
                ("poll-first",before+first_poll,6)]
    for name,rows,end in versions:
        effects = dict(c.effects(rows))
        for mix in ("packed","only8"):
            for measure in ("within","paid_within","paid_live"):
                def gain(u,n):
                    sign = -1 if measure=="paid_live" else 1
                    return [sign*x for x in effects[u,mix,measure,n,"with-without"]]
                values = {"473 at 125":gain(473,125),"715 at 122":gain(715,122)}
                values["128-129"] = [a-b-d+e for a,b,d,e in zip(
                    gain(473,128),gain(715,128),gain(473,129),gain(715,129),strict=True)]
                for label,seq in values.items():
                    start = 2 if label=="128-129" else 0
                    sample = seq[start:end]
                    require(len(seq)==6 and len(sample)==end-start,"schedule count")
                    yield dict(setting=name,schedules=end,mix=mix,basis=measure,
                               contrast=label,n=len(sample),us=fmean(sample),
                               positive=sum(x>0 for x in sample),
                               **{f"r{i+1}":x if start<=i<end else "" for i,x in enumerate(seq)})


def analyze(target):
    points,seen,stages,runs,plans,setups = {},set(),[],{},[],{}
    for setting in SETTINGS:
        folder = HERE/setting
        rows,counts,cost,setup,ids = c.read_run(folder/"samples")
        ref = m.HERE.parent/"hosts"/setting/"samples/check"
        require(setup==(read(ref/"machine.json"),read(ref/"binaries.json")),"different guest")
        require(not seen.intersection(ids),"repeated sample")
        seen.update(ids)
        points.update(c.windows(folder,setting,cost))
        stages.extend(dict(setting=setting,**d) for d in cost)
        plans.extend(dict(setting=setting,**d) for d in counts)
        runs[setting] = rows
        setups[setting] = setup
    first,rows = extra(GAP/"poll","poll","j6",setups["poll"],seen)
    controls = [extra(GAP/"after"/s,s,CONTROL,setups[s],seen)[0] for s in SETTINGS]
    require(len(seen)==17 and len(points)==14,"complete boots")
    sequence(points,first,stopped(read(GAP/"stopped.json")),controls)
    result = list(c.series(runs))
    checks = list(c.predict(runs,plans))
    versions = list(sensitivity(runs,rows))
    require(len(versions)==90,"sensitivity checks")
    target.mkdir()
    d = target/"tables"
    d.mkdir()
    save(d/"stages.csv",stages)
    save(d/"plans.csv",plans)
    save(d/"prices.csv",[dict(setting=s,**r) for s,v in runs.items() for r in v])
    save(d/"estimates.csv",result)
    save(d/"predictions.csv",checks)
    save(target/"sensitivity.csv",versions)
    for r in checks:
        print(r["setting"],r["updates"],"first skip",r["first_skip"],
              "change in saving %+.3f, with ANALYZE %+.3f" % (r["saving"],r["paid_saving"]))
    print("Six complete pairs, four controls, one extra Poll boot and one interrupted run.")


if __name__=="__main__":
    require(__debug__,"run without -O")
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("--out",type=Path,help="write to a new directory")
    args = cli.parse_args()
    if args.out:
        analyze(args.out)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"result"
            analyze(fresh)
            def files(root):
                return {f.name:f.read_bytes() for f in root.iterdir()}
            require(files(fresh/"tables")==files(HERE/"tables"),"saved tables")
            require((fresh/"sensitivity.csv").read_bytes()==(GAP/"sensitivity.csv").read_bytes(),
                    "choice of Poll boot")
            print("Matched the tables and the comparison across the restart.")
