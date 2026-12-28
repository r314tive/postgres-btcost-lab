"""Run a sealed set of labeled probes through the original native Workbench adapter."""
import argparse
import json
from pathlib import Path
import random
import re
import time
import trial
from trial import LAB,VAR,sha,require

CORE = ("trial.py","run_signal.py")
FIELDS = "leaves candidates skipped attempts dead maxdead marked covered writes".split()
ORIGINAL = trial.decode


def decode(log, arm, hotver):
    # psql emits NOTICE on its error stream, which Workbench forwards.
    events = []
    clean = []
    label = None
    for line in log.splitlines(True):
        start = re.match(r"^(?:CASE|OBS|LAB) (\w+)",line)
        if start:
            label = start[1]
        m = re.search(r"\bLAB(BT|HEAP) (acct_(?:u|ver)) ([0-9 ]+)\s*$",line)
        if m:
            vals = list(map(int,m[3].split()))
            keys = FIELDS if m[1]=="BT" else ["heap"]
            require(len(vals)==len(keys),m[1])
            events.append(dict(label=label, index=m[2], **dict(zip(keys,vals))))
        elif "LABBT " in line or "LABHEAP " in line:
            raise ValueError("unexpected instrumented relation")
        elif line.startswith("BENCH "):
            events.append(dict(bench=json.loads(line[6:])))
        else:
            clean.append(line)
    plans,cat,result = ORIGINAL("".join(clean),arm,hotver)
    cat["events"]=events
    return plans,cat,result


def schedule(names,builds,seed,reps):
    rng = random.Random(seed)
    names = sorted(names)
    rng.shuffle(names)
    queue = []
    for name in names:
        case,arm = name[:-4].split("-",1)
        order = list(builds)
        rng.shuffle(order)
        queue.extend((case,arm,v) for v in order)
    return [[*job,j] for j in range(reps) for job in (queue if j%2==0 else queue[::-1])]


def execute(name,builds,seed,reps):
    import fcntl
    lock = (LAB/"batch.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
    trial.decode=decode
    home = LAB/name
    sql = dict(x.split("  ",1)[::-1] for x in (home/"SHA256SUMS").read_text().splitlines())
    queue = schedule(sql,builds,seed,reps)
    bins = {v:sha((VAR/v/"bin/postgres").read_bytes()) for v in builds}
    require(len(set(bins.values()))==len(builds),"identical binaries")
    recipe = dict(stage=name,seed=seed,builds=builds,reps=reps,queue=queue,binaries=bins,sql=sql,
                  code={k:sha((LAB/k).read_bytes()) for k in CORE},
                  patches={v:sha((LAB/"patches"/(v+".patch")).read_bytes()) for v in set(builds)|{"project"}})
    data = (json.dumps(recipe,sort_keys=True,indent=1)+"\n").encode()
    out = LAB/"results"/name
    out.mkdir(exist_ok=True,parents=True)
    spec = out/"schedule.json"
    if not spec.exists():
        spec.write_bytes(data)
    require(spec.read_bytes()==data, "changed schedule")
    for i,job in enumerate(queue):
        case,arm,v,rep = job
        path = out/f"{i:04d}.json"
        key = case+"-"+arm+".sql"
        if path.exists():
            row=json.loads(path.read_bytes())
        else:
            require(not (LAB/"pause").exists(),"paused")
            body = (home/key).read_bytes()
            require(sha(body)==sql[key],key)
            row=trial.run(case,arm,v,rep,body)
            row.update(stage=name,index=i)
            events=row["catalog"]["events"]
            require((v=="trace")==any("leaves" in e for e in events),"missing B-tree trace")
            temp=path.with_suffix(".tmp")
            temp.write_bytes((json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode())
            temp.replace(path)
        require([row[k] for k in ("case","arm","build","rep")]==job and
                row["binary_sha"]==bins[v] and row["source_sha"]==sql[key],job)
        print(name,i+1,len(queue),*job,*[row["plans"][k]["Plan"]["Shared Hit Blocks"]
                                          for k in ("hot","cold")],flush=True)
    (out/"complete").write_text(sha(data)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("seed",type=int)
    cli.add_argument("reps",type=int)
    cli.add_argument("builds",nargs="+")
    args=cli.parse_args()
    require(all(re.fullmatch(r"[a-z][a-z0-9_]*",v) for v in [args.name,*args.builds]),"names")
    execute(args.name,args.builds,args.seed,args.reps)
