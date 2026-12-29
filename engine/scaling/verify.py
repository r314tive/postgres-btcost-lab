"""Check one running stage or all archived Workbench receipts."""
from argparse import ArgumentParser
from collections import defaultdict
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil

import study
import audit_runs
import records
from evidence import require, route

HERE = study.HERE
SOURCE = study.source()
UNIT = 1_000  # ns per microsecond
CLOCKS = ("elapsed", "start", "work", "gap", "reply")
STATS = ("client", "backend", "client_wait", "backend_wait", "last_cpu", "last_wait", "monitor")
EXTRA = ("last_hot", "last_first", "overlap")
TIMED = dict((s, (jobs, blocks, calls)) for s,jobs,blocks,calls in study.planned())


def allowed(cpus, policy, rank, epoch, w):
    shift = (rank+epoch) % 6
    rotated = cpus[shift:] + cpus[:shift]
    if policy == "paired":
        return [rotated[w]]
    return sorted(rotated[:{"four":4,"two":2}.get(policy,6)])


def plans(session, calls, build, label):
    require(session["counts"] == [[[8,5]]*2, [[8+4*calls,5]]*2], label)
    (a,), (b,) = session["plans"]
    a,b = a["Plan"],b["Plan"]
    for p in (a,b):
        require(p["Actual Loops"] == p["Actual Rows"] == 1, label)
    require("Route" not in a and route(a) == "U", label)
    require(("Route" in b) == (build in records.patches.PARENTS), label)
    return route(b)


def add_pid(seen, value):
    require(type(value) is int and value > 0 and value not in seen, "session identity")
    seen.add(value)


def measure(wall, monitor, workers, total, first):
    """Integer numerators in ns times reader count for the additive parts."""
    n = len(workers)
    last = max(range(n), key=lambda i: workers[i][2])
    s = [w[1] for w in workers]
    f = [w[2] for w in workers]
    finish = f[last]
    parts = (n*wall, sum(s), sum(f)-sum(s), n*finish-sum(f), n*(wall-finish))
    require(parts[0] == sum(parts[1:]) and min(parts) >= 0, "wall clock")
    out = {k:v/(UNIT*total*n) for k,v in zip(CLOCKS, parts)}
    if monitor:
        run = [w[4]+w[7] for w in workers]
        wait = [w[5]+w[8] for w in workers]
        raw = [sum(w[i] for w in workers) for i in (4,7,5,8)]
        raw.extend([run[last], wait[last], monitor])
        out.update({k:v/(UNIT*total) for k,v in zip(STATS,raw)})
    out.update(last_hot=int(workers[last][0]>0), last_first=int(last==first),
               overlap=max(0,min(f)-max(s))/wall)
    return out


def client(data, stage, job):
    case, _, build, rep = job
    profile, e = study.INFO[stage]
    epoch = max(e, 0)
    rank = (study.CHECK if e < 0 else study.CASES).index(case)
    require(data["source"] == SOURCE and data["libpq"] >= 190000, "client")
    require((data["profile"],data["epoch"],data["rank"]) == (profile,epoch,rank), job)
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0, "CPU list")
    fresh = profile == 2
    modes = 4 if profile == 0 else 2
    groups = list(study.groups(profile, epoch, rank))
    require(len(data["groups"]) == len(groups), job)
    for slot, (group, expected) in enumerate(zip(data["groups"],groups)):
        code,n,calls,policy = expected
        label = (stage,job,policy,n)
        require((group["code"],group["n"],group["calls"]) == (code,n,calls), label)
        readers = group["workers"]
        require(len(readers)==n, label)
        pids = set()
        paths = [[] for _ in range(modes)]
        for w,reader in enumerate(readers):
            add_pid(pids, reader["pid"])
            require(reader["cpus"] == allowed(cpus,policy,rank,epoch,w), label)
            require(len(reader["sessions"]) == (0 if fresh else modes), label)
            for m,session in enumerate(reader["sessions"]):
                add_pid(pids,session["pid"])
                paths[m].append(plans(session,calls,build,label))
        schedule = list(study.design(profile,epoch,rank,n))
        require(len(group["blocks"])==len(schedule), label)
        measured = not fresh and policy != "plain"
        blocks = defaultdict(list)
        for block, spec in zip(group["blocks"],schedule):
            mode,arm,pair,hot,first,wall,monitor,*workers = block
            require((mode,arm,pair,hot,first)==spec and len(workers)==n, label)
            require(type(wall) is int and 0<wall<240*10**9, label)
            require(type(monitor) is int and 0<=monitor<240*10**9 and
                    (monitor>0)==measured, "monitor")
            require([w[0] for w in workers]==study.counts(n,calls,mode,hot), label)
            for reader, trace in zip(readers,workers):
                require(len(trace)==(10 if measured else 4) and
                        all(type(x) is int and x>=0 for x in trace), label)
                _,start,finish,pid,*counters = trace
                require(start<finish<=wall, "outside parent timer")
                if fresh:
                    add_pid(pids,pid)
                else:
                    require(pid==reader["sessions"][mode]["pid"], "wrong backend")
                if measured:
                    require(min(counters[i] for i in (0,2,3,5))>0, "missing scheduler data")
            blocks[mode,arm].append(measure(wall,monitor,workers,n*calls,first))
        for (m,a), rows in sorted(blocks.items()):
            require(len(rows)==4, label)
            rates = {k:fsum(r[k] for r in rows)/4 for k in rows[0]}
            yield dict(stage=stage,case=case,build=build,rep=rep,slot=slot,
                       policy=policy,n=n,calls=n*calls,mode=study.MODES[m],arm="AB"[a],
                       paths="".join(paths[m]) if a else "U"*n, **rates)


def exact_files(lab, sql, stages=study.STAGES):
    for stage,files in sql.items():
        require({f.name:f.read_bytes() for f in (lab/stage).glob("*.sql")}==files,stage)
        actual = {f.name for f in (lab/"results"/stage).iterdir()}
        expected = {p.split("/")[2] for p in records.names({stage:files},stages)
                    if p.startswith("results/")}
        require(actual==expected, "missing or extra record for "+stage)


def from_lab(lab, root, sql, stages=study.STAGES):
    exact_files(lab,sql,stages)
    for name in records.names(sql,stages):
        kind,stage,sub = name.split("/")
        dest = root/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        if kind=="sql":
            dest.write_bytes(sql[stage][sub])
        else:
            try:
                os.link(lab/name, dest)
            except OSError:
                shutil.copyfile(lab/name, dest)


def verify(root, sql, out):
    """Yield the four-block means. Require exact totals in every stage."""
    count = audit_runs.inspect(root,out)
    require(count==sum(TIMED[s][0] for s in sql), "cluster count")
    ids = set()
    for stage,files in sql.items():
        schedule = records.queue(root,files,stage,study.STAGES)
        blocks = calls = 0
        for i,job in enumerate(schedule["queue"]):
            raw = (root/"results"/stage/f"{i:04d}.json").read_bytes()
            require(0<len(raw)<=2**21, job)
            row = json.loads(raw)
            records.receipt(row,schedule,i,files)
            data = row["catalog"]["steps"]["scale"]
            ids.add((tuple(data["cpus"]),data["libpq"]))
            for cluster in client(data,stage,job):
                blocks += 4
                calls += 4*cluster["calls"]
                yield cluster
        require((len(schedule["queue"]),blocks,calls)==TIMED[stage], stage)
        print(f"{stage} verified {len(schedule['queue'])} clusters, {blocks} blocks, {calls} calls")
    require(len(ids)==1, "changed CPU list or libpq")


def archive_sets():
    yield "checks",study.CONTROLS
    for i in range(1,study.EPOCHS+1):
        yield f"{i:02d}",tuple(k+str(i) for k in "wps")


def check_stage(lab, stage):
    sql = {stage:study.frozen()[stage]}
    with TemporaryDirectory() as work:
        root = Path(work)
        from_lab(lab,root,sql)
        for _ in verify(root,sql,root/"audit"):
            pass


if __name__ == "__main__":
    require(__debug__, "run without -O")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=list(study.STAGES), required=True)
    parser.add_argument("--lab", type=Path, required=True)
    args = parser.parse_args()
    check_stage(args.lab, args.stage)
