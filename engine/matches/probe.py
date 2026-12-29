"""Vary the rows with ver = 7. Use a full checkout or put this next to btcost-linux."""
from argparse import ArgumentParser
from functools import lru_cache
from itertools import product
from math import fsum
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import json
import os
import shutil
import socket
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
for src in (HERE.parent/"hosts",HERE/"btcost-linux/engine/hosts",HERE/"btcost-ready/source/engine/hosts"):
    if (src/"workload.py").is_file():
        sys.path.insert(0,str(src))
        break
else:
    raise RuntimeError("need the lab source or the extracted kit next to probe.py")

import workload as w
import machine
import run
import readback
from workload import records,require,digest,Followup
from price_stats import split
from rotate_stats import contrast

UPDATES = (473,715)
ENTRIES = (16,64,112)
BASE = {473:("small",5),715:("middle",50)}
BUILDS = w.y.BUILDS
STAGES = {"vcheck":(430301,1,list(BUILDS))}
STAGES.update({f"v{i}":(430301+31*i,2,list(BUILDS)) for i in range(1,7)})


def cells(stage):
    require(stage in STAGES,"unknown schedule")
    pairs = ((473,32),(715,84)) if stage=="vcheck" else product(UPDATES,ENTRIES)
    return {f"u{u}v{v}":(u,v) for u,v in pairs}


def reference(stage):
    return "y1" if stage=="vcheck" else "y"+stage[1:]


@lru_cache(maxsize=1)
def original():
    return w.y.frozen()


def inputs(stage):
    sql = {}
    for case,(u,v) in cells(stage).items():
        name,old = BASE[u]
        template = original()[reference(stage)][name+"-pinned-live.sql"]
        marker = f"mod((i-12)*719,1988)<{old} THEN 7".encode()
        require(template.count(marker)==1 and template.count(f"FOR i IN 1..{u} LOOP".encode())==1,
                "unexpected SQL")
        require(sum((i*719)%1988<v-1 for i in range(1988))==v-1,"extra rows")
        sql[case+"-pinned-live.sql"] = template.replace(marker,f"mod((i-12)*719,1988)<{v-1} THEN 7".encode())
    return {stage:sql}


def plans(data,build,u,v):
    """Keep predictions separate from errors in the measurements."""
    if build not in ("kfixed","kknown"):
        return True
    pairs = []
    for group in data["groups"]:
        for worker in group["workers"]:
            for session in worker["sessions"]:
                observations = [r[0]["Plan"] for r in session["plans"]]
                for i in (1,2,3,4,5):
                    p = observations[i]
                    key7 = i in (1,3,5)
                    target = (u+1,v) if key7 else (1,-1)
                    if build=="kknown" and i in (3,4):
                        target = (-1,-1)
                    pairs.append(p["Route"]==("V" if key7 else "U") and
                                 (p["First TIDs"],p["V TIDs"])==target)
    require(len(pairs)==4*4*4*5,"plan count")
    return all(pairs)


def client(data,stage,job):
    case,arm,build,rep = job
    u,v = cells(stage)[case]
    # The ordinary verifier uses the name to recover the original reader rank.
    old = (BASE[u][0],arm,build,rep)
    rows = list(w.check_rotate.client(data,reference(stage),old))
    ok = plans(data,build,u,v)
    for r in rows:
        if build=="kknown" and r["arm"]=="B":
            ok = ok and r["Choose opens V 7"]==r["Choose 7"] and r["Choose opens V 8"]==0
    for r in rows:
        yield dict(r,case=case,stage=stage,updates=u,entries=v,predicted=ok)


def suite():
    return Followup(sys.modules[__name__],"rotate",client,None,64,70778880,w.check_rotate.price.ADDED)


def prices(rows,stage):
    key = lambda r:(r["case"],r["mode"],r["build"],r["arm"],r["rep"],r["rotation"])
    values = {key(r):r["elapsed"] for r in rows}
    order = range(STAGES[stage][1])
    axes = cells(stage),w.study.MODES,BUILDS,"ABCD",order,range(4)
    require(len(values)==len(rows) and set(values)==set(product(*axes)),"incomplete or duplicate cells")
    for case,(u,v) in cells(stage).items():
        ok = all(r["predicted"] for r in rows if r["case"]==case)
        for mix in w.study.MODES:
            arms = {}
            def avg(b,a):
                return fmean(values[case,mix,b,a,i,j] for i,j in product(order,range(4)))
            for build in BUILDS:
                arms[build] = split(*(avg(build,a) for a in "ABCD"))
            f = arms["kfixed"]
            metrics = contrast(arms)
            live = (f["B"]+f["D"])/2
            require(abs(f["A"]-live-metrics["within"])<1e-8 and
                    abs(metrics["gross"]-metrics["cost"]-metrics["net"])<1e-8,"accounting")
            yield dict(stage=stage,updates=u,entries=v,mix=mix,predicted=int(ok),
                       original=f["A"],live=live,native=(arms["native"]["B"]+arms["native"]["D"])/2,
                       **metrics)


def show(rows,stage):
    for r in prices(rows,stage):
        if r["mix"]=="packed":
            print(stage,r["updates"],r["entries"],"on one connection %+.3f, against stock %+.3f, "
                  "cost over replay %+.3f us" % (r["within"],r["against_stock"],r["cost"]),
                  "path and counts as expected" if r["predicted"] else "failed path prediction")


def read(folder):
    stage = folder.name
    require(stage in STAGES,"stage")
    files = {"binaries.json","machine.json","runs.tar.gz","clock.json","files.json"}
    require({p.name for p in folder.iterdir()}==files,"incomplete sample")
    for p in folder.iterdir():
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=24*1024**2,p.name)

    def get(name):
        return json.loads((folder/(name+".json")).read_bytes())

    require(get("files")=={n:digest((folder/n).read_bytes()) for n in files-{"files.json"}},"file digests")
    host,bins,clock = get("machine"),get("binaries"),get("clock")
    machine.validate(host)
    require(set(bins)==readback.BINARIES and len(set(bins.values()))==10,"programs")
    require(clock["source"]==digest(Path(__file__).read_bytes()) and clock["stage"]==stage,"source")
    sql = inputs(stage)
    with TemporaryDirectory() as work:
        root = Path(work)
        records.unpack(folder/"runs.tar.gz",root,sql,STAGES)
        rows = list(suite().verify(root,sql,root/"audit"))
        times = []
        for p in (root/"results"/stage).glob("[0-9][0-9][0-9][0-9].json"):
            job = json.loads(p.read_bytes())
            require(job["binary_sha"]==bins[job["build"]] and job["cli_sha"]==bins["workbench"],
                    "binaries")
            require(job["catalog"]["steps"]["rotate"]["cpus"]==host["cpus"],"CPUs")
            times.append(job["wall_s"])
    count = 8 if stage=="vcheck" else 48
    require(len(times)==count and len(rows)==count*64,"observations")
    timed = fsum(x["elapsed"] for x in rows)*.00384
    driver = clock["elapsed_ns"]/1e9
    require(0<timed<fsum(times)<=driver+.001*count,"clocks")
    cost = dict(stage=stage,clusters=count,blocks=len(rows)*4,calls=len(rows)*3840,
                timed_s=timed,cluster_s=fsum(times),driver_s=driver)
    return rows,cost,host,bins


def reuse(base,root,kind,cpus):
    check = readback.read(base/"samples/check")
    host = machine.prepare(kind or check.host["kind"],cpus or ",".join(map(str,check.host["cpus"])))
    require(check.host==host and run.binaries(base)==check.bins,"controls on another setup")
    root.mkdir(mode=0o700)
    for name in ("tmp","samples","lab"):
        (root/name).mkdir()
    for name in ("pgworkbench","wb","b8"):
        (root/name).symlink_to(base/name)
    for name in ("lab/driver.py","lab/trial.py","lab/run_signal.py"):
        shutil.copyfile(base/name,root/name)
    for name in ("lab/conf","lab/patches"):
        shutil.copytree(base/name,root/name)
    require(run.binaries(root)==check.bins,"program copy")
    return host,check.bins


def collect(root,host,binaries,stage):
    lab = root/"lab"
    out = root/"samples"/stage
    out.mkdir()
    require(not (lab/"pause").exists(),"paused")
    sql = inputs(stage)
    w.study.earlier.old.write(sql[stage],lab/stage)
    seed,reps,builds = STAGES[stage]
    env = dict(PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",HOME=str(root),TMPDIR=str(root/"tmp"))
    print("BEGIN",stage,flush=True)
    start = time.monotonic_ns()
    sp.run([sys.executable,"-B","lab/driver.py",stage,str(seed),str(reps),"15633",*builds],
           env=env,cwd=root,check=True)
    elapsed = time.monotonic_ns()-start
    print("END",stage,flush=True)
    require(machine.inventory(host["kind"],host["cpus"])==host and run.binaries(root)==binaries,
            "changed setup")
    records.pack(lab,out/"runs.tar.gz",sql,STAGES)
    run.write_json(out/"machine.json",host)
    run.write_json(out/"binaries.json",binaries)
    run.write_json(out/"clock.json",dict(stage=stage,elapsed_ns=elapsed,source=digest(Path(__file__).read_bytes())))
    run.write_json(out/"files.json",{f.name:digest(f.read_bytes()) for f in out.iterdir()})
    rows,_,_,_ = read(out)
    show(rows,stage)


def main():
    parser = ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("folder",type=Path,help="new working directory or one saved schedule")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--read",action="store_true",help="verify a saved schedule offline")
    mode.add_argument("--build",type=Path,nargs=2,metavar=("RULES","PRICE"),help="use the two source builds")
    mode.add_argument("--checked",type=Path,help="use the installed programs after the controls")
    parser.add_argument("--stage",choices=(*STAGES,"all"),default="all")
    parser.add_argument("--kind",choices=machine.KINDS)
    parser.add_argument("--cpus")
    args = parser.parse_args()
    require(__debug__ and sys.version_info>=(3,10),"Python 3.10+ without -O")
    if args.read:
        require(args.kind is None and args.cpus is None and args.stage=="all","use --read alone")
        rows,_,_,_ = read(args.folder)
        show(rows,args.folder.name)
        return
    require(sys.platform=="linux" and os.geteuid()!=0,"run as an ordinary Linux user")
    os.umask(0o077)
    root = args.folder.resolve()
    require(not args.folder.is_symlink() and not root.exists() and root.parent.is_dir()
            and len(str(root))<=35 and all(c.isascii() and (c.isalnum() or c in "/._-")
                                           for c in str(root)),"new short absolute directory")
    with socket.socket() as test:
        test.bind(("127.0.0.1",15633))
    if args.checked:
        host,binaries = reuse(args.checked.resolve(),root,args.kind,args.cpus)
    else:
        host = machine.prepare(args.kind or "unknown",args.cpus)
        binaries = run.setup(args.build[0].resolve(),args.build[1].resolve(),root)
    for name in STAGES if args.stage=="all" else (args.stage,):
        collect(root,host,binaries,name)


if __name__=="__main__":
    main()
