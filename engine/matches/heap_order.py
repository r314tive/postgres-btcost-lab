"""Insert the same rows in two orders. See layout/plan.md."""
from argparse import ArgumentParser
from itertools import product
from math import fsum, isfinite
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import json
import os
import re
import socket
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe as p
from probe import BASE, BUILDS, UPDATES, require, digest, w, run, machine, records

COUNTS = (64,112)
LAYOUTS = ("spread","close")
CONTROL = "gcheck"
STAGES = {CONTROL:(870151,1,list(BUILDS))}
STAGES.update({f"g{i}":(870151+37*i,2,list(BUILDS)) for i in range(1,7)})
PROBE = "34593050ed8e5487500861d32e640fcefa76fda745522b84511f32b75e86003a"

# After the timed calls, with the other connection still writing to code 7.
# Code 9 has already had its own 1,199 committed updates.
OBSERVE = r"""\echo STEP layout
WITH visible AS (
    SELECT right(code,5)::int AS i, code, tenant, ver, pad, ctid::text AS loc FROM acct
)
SELECT json_build_object(
    'rows', count(*), 'distinct', count(DISTINCT i),
    'correct', count(*) FILTER (WHERE tenant=1 AND pad='x' AND i BETWEEN 1 AND 12000
       AND code='account-code-with-long-name-' || lpad(i::text,40,'0')
       AND ver=CASE WHEN i=9 THEN 3199
                    WHEN i BETWEEN 12 AND 1999 AND mod((i-12)*719,1988)<@extra THEN 7
                    WHEN i>2000 THEN i+100000 ELSE i END),
    'order_sha', encode(sha256(convert_to(
        string_agg(i::text, ',' ORDER BY loc::tid) FILTER (WHERE i<>9), 'UTF8')), 'hex'),
    'matches', json_agg(json_build_array(i,loc) ORDER BY i) FILTER (WHERE ver=7),
    'cold', json_agg(json_build_array(i,loc) ORDER BY i) FILTER (WHERE ver=8),
    'freq', (SELECT most_common_freqs[array_position(most_common_vals::text::int[],7)]::float8
             FROM pg_stats WHERE schemaname='public' AND tablename='acct'
             AND attname='ver' AND NOT inherited),
    'writing', EXISTS (SELECT FROM pg_locks WHERE relation='acct'::regclass
             AND pid<>pg_backend_pid() AND mode='RowExclusiveLock' AND granted)
) FROM visible;
"""


def cells(stage):
    require(stage in STAGES,"schedule")
    pairs = ((473,32),(715,84)) if stage==CONTROL else product(UPDATES,COUNTS)
    return {f"u{u}v{n}{s}":(u,n,s) for u,n in pairs for s in LAYOUTS}


def template(stage):
    return "y1" if stage==CONTROL else "y"+stage[1:]


def candidates(n):
    values = sorted(range(12,2000),key=lambda i:(i-12)*719%1988)
    return values[:n-1]


def seats():
    """A fixed permutation. Assigning a seat doesn't change a column value."""
    source = candidates(112)
    target = list(range(12,123))
    order = dict(zip(source,target,strict=True))
    other = sorted(set(target)-set(source))
    empty = sorted(set(source)-set(target))
    order.update(zip(other,empty,strict=True))
    require(sorted(order)==sorted(order.values()),"not a permutation")
    return {i:j for i,j in order.items() if i!=j}


def inputs(stage):
    require(digest(Path(p.__file__).read_bytes())==PROBE,"probe.py")
    order = "CASE i "+" ".join(f"WHEN {i} THEN {j}" for i,j in sorted(seats().items()))+" ELSE i END"
    sql = {}
    for case,(u,n,s) in cells(stage).items():
        name,old = BASE[u]
        body = p.original()[template(stage)][name+"-pinned-live.sql"]
        marker = f"mod((i-12)*719,1988)<{old} THEN 7".encode()
        before = b"AS g(i);"
        where = b"\\echo :wire_result\n"
        require(all(body.count(t)==1 for t in (marker,before,where,f"FOR i IN 1..{u} LOOP".encode())),
                "template")
        # CASE ... ELSE i END can itself be named i. Sort by the input column.
        key = "g.i" if s=="spread" else order
        query = body.replace(marker,f"mod((i-12)*719,1988)<{n-1} THEN 7".encode())
        query = query.replace(before,("AS g(i) ORDER BY "+key+";").encode())
        audit = OBSERVE.replace("@extra",str(n-1)).encode()
        sql[case+"-pinned-live.sql"] = query.replace(where,where+audit)
    return {stage:sql}


def client(data,stage,job):
    case,arm,build,rep = job
    u,n,s = cells(stage)[case]
    old = BASE[u][0],arm,build,rep
    for row in w.check_rotate.client(data,template(stage),old):
        yield dict(row,stage=stage,case=case,updates=u,entries=n,layout=s)


def suite():
    return p.Followup(sys.modules[__name__],"rotate",client,None,64,94371840,
                      w.check_rotate.price.ADDED)


def order_digest(layout):
    """Only code 9 has a new visible version by the time we read the table."""
    require(layout in LAYOUTS,"unknown layout")
    order = seats() if layout=="close" else {}
    ids = sorted(range(1,12001),key=lambda i:order.get(i,i))
    return digest(",".join(str(i) for i in ids if i!=9).encode())


def count_pages(observation,n,layout):
    r = observation
    require(r["rows"]==r["distinct"]==r["correct"]==12000 and r["writing"] is True,
            "logical table or writer")
    require(r["order_sha"]==order_digest(layout),"heap order")
    require(isinstance(r["freq"],float) and isfinite(r["freq"]) and abs(r["freq"]*12000-n)<.001,
            "frequency")
    require([i for i,_ in r["matches"]]==[7,*sorted(candidates(n))]
            and [i for i,_ in r["cold"]]==[8],"matching codes")
    loc = [v for i,v in r["matches"]+r["cold"]]
    require(len(set(loc))==len(loc) and all(re.fullmatch(r"\(\d+,[1-9]\d*\)",v) for v in loc),
            "tuple location")
    blocks = [int(x[1:].split(",")[0]) for x in loc[:-1]]
    return dict(pages=len(set(blocks)),hot=loc[0],cold=loc[-1],freq=r["freq"])


def inspect(job,stage,host,bins):
    case,build = job["case"],job["build"]
    u,n,s = cells(stage)[case]
    require(job["binary_sha"]==bins[build] and job["cli_sha"]==bins["workbench"],"programs")
    steps = job["catalog"]["steps"]
    data = steps["rotate"]
    require(data["cpus"]==host["cpus"] and steps["readstate"]["writer"],"workload")
    counts = count_pages(steps["layout"],n,s)
    for k,index,removed in (("hot_force_ver","acct_ver",n-1),("cold_force_ver","acct_ver",0),
                            ("hot_force_u","acct_u",0),("cold_force_u","acct_u",0)):
        plan = job["plans"][k]["Plan"]
        require(plan["Index Name"]==index and plan["Actual Loops"]==plan["Actual Rows"]==1
                and plan.get("Rows Removed by Filter",0)==removed,"forced scan")
    paths = p.plans(data,build,u,n)
    openings = 0
    if build=="kknown":
        plans = [z["plans"][-1][0]["Plan"] for g in data["groups"] for worker in g["workers"]
                 for z in worker["sessions"]]
        openings = sum(t["Choose opens V 7"] for t in plans)
        paths &= openings==46080 and all(t["Choose opens V 8"]==0 for t in plans)
    expected = (1 if n==32 else 2) if s=="close" else (22 if n==32 else 29)
    return dict(stage=stage,case=case,updates=u,entries=n,layout=s,build=build,rep=job["rep"],
                **counts,expected=expected,page_ok=int(counts["pages"]==expected),
                path_ok=int(paths),open7=openings)


def prices(rows,checks,stage):
    key = lambda r:(r["case"],r["mode"],r["build"],r["arm"],r["rep"],r["rotation"])
    values = {key(r):r["elapsed"] for r in rows}
    order = range(STAGES[stage][1])
    axes = cells(stage),w.study.MODES,BUILDS,"ABCD",order,range(4)
    require(len(values)==len(rows) and set(values)==set(product(*axes)),"blocks")
    require(len(checks)==len({(r["case"],r["build"],r["rep"]) for r in checks})
            ==len(cells(stage))*len(BUILDS)*len(order),"cluster counts")
    for u,n in set((u,n) for u,n,s in cells(stage).values()):
        pair = [r for r in checks if (r["updates"],r["entries"])==(u,n)]
        require(len({(r["freq"],r["hot"],r["cold"]) for r in pair})==1,"frequency or target moved")
    for case,(u,v,s) in cells(stage).items():
        group = [r for r in checks if r["case"]==case]
        require(len(group)==len(BUILDS)*len(order),"cluster group")
        for mix in w.study.MODES:
            def avg(b,a):
                return fmean(values[case,mix,b,a,i,j] for i,j in product(order,range(4)))
            means = {b:p.split(*(avg(b,a) for a in "ABCD")) for b in BUILDS}
            f = means["kfixed"]
            metrics = p.contrast(means)
            live = (f["B"]+f["D"])/2
            require(abs(f["A"]-live-metrics["within"])<1e-8 and
                    abs(metrics["gross"]-metrics["cost"]-metrics["net"])<1e-8,"accounting")
            yield dict(stage=stage,updates=u,entries=v,layout=s,mix=mix,
                       original=f["A"],live=live,native=(means["native"]["B"]+means["native"]["D"])/2,
                       **metrics)


def show(checks):
    for r in checks:
        if r["build"]=="kknown" and not r["rep"]:
            print(r["case"],r["pages"],"pages,",r["open7"],"openings on key 7")
    total = sum(1 for r in checks if not r["path_ok"] or not r["page_ok"])
    print(total,"clusters with a failed prediction out of",len(checks))


def read(folder):
    stage = folder.name
    require(stage in STAGES,"stage")
    files = {"binaries.json","machine.json","runs.tar.gz","clock.json","files.json"}
    require({p.name for p in folder.iterdir()}==files,"incomplete sample")
    for file in folder.iterdir():
        require(file.is_file() and not file.is_symlink() and 0<file.stat().st_size<=24*1024**2,file.name)

    def get(name):
        return json.loads((folder/(name+".json")).read_bytes())

    require(get("files")=={n:digest((folder/n).read_bytes()) for n in files-{"files.json"}},"file digests")
    host,bins,clock = get("machine"),get("binaries"),get("clock")
    machine.validate(host)
    require(set(bins)==p.readback.BINARIES and len(set(bins.values()))==10,"programs")
    require(clock["source"]==digest(Path(__file__).read_bytes()) and clock["stage"]==stage,"source")
    sql = inputs(stage)
    with TemporaryDirectory() as work:
        root = Path(work)
        records.unpack(folder/"runs.tar.gz",root,sql,STAGES)
        rows = list(suite().verify(root,sql,root/"audit"))
        times,checks = [],[]
        for f in sorted((root/"results"/stage).glob("[0-9][0-9][0-9][0-9].json")):
            job = json.loads(f.read_bytes())
            checks.append(inspect(job,stage,host,bins))
            times.append(job["wall_s"])
    count = 16 if stage==CONTROL else 64
    require(len(times)==count and len(rows)==count*64,"observations")
    timed = fsum(x["elapsed"] for x in rows)*.00384
    driver = clock["elapsed_ns"]/1e9
    require(0<timed<fsum(times)<=driver+.001*count,"clocks")
    cost = dict(stage=stage,clusters=count,blocks=len(rows)*4,calls=len(rows)*3840,
                timed_s=timed,cluster_s=fsum(times),driver_s=driver)
    return list(prices(rows,checks,stage)),checks,cost,host,bins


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
    _,checks,_,_,_ = read(out)
    show(checks)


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
        _,checks,_,_,_ = read(args.folder)
        show(checks)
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
        host,binaries = p.reuse(args.checked.resolve(),root,args.kind,args.cpus)
    else:
        host = machine.prepare(args.kind or "unknown",args.cpus)
        binaries = run.setup(args.build[0].resolve(),args.build[1].resolve(),root)
    for name in STAGES if args.stage=="all" else (args.stage,):
        collect(root,host,binaries,name)


if __name__=="__main__":
    main()
