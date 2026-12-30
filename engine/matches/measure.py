"""Include or omit one column in ANALYZE. See limit/plan.md for the two cutoffs."""
from argparse import ArgumentParser
from itertools import product
from math import fsum, isfinite
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
import json
import os
import socket
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe as p
from probe import BASE, BUILDS, UPDATES, require, digest, w, run, machine, records

# Preserve the reader positions and release order from the earlier SQL.
PAGES = {473:195,715:199}
LAST = {473:124,715:121}
COUNTS = {u:(v,v+1,128,129) for u,v in LAST.items()}
STATS = ("with","without")
CONTROL = "jcheck"
STAGES = {CONTROL:(790601,1,list(BUILDS))}
STAGES.update({f"j{i}":(790601+41*i,2,list(BUILDS)) for i in range(1,7)})
PROBE = "34593050ed8e5487500861d32e640fcefa76fda745522b84511f32b75e86003a"

# Use server timestamps on either side of the ANALYZE statement. The two
# client round trips count. The pg_stats query follows both timestamps.
COLUMNS = r"""SELECT clock_timestamp() AS started \gset lab_
ANALYZE acct (%s);
SELECT round(1000000 * extract(epoch FROM clock_timestamp()
             - :'lab_started'::timestamptz))::bigint AS elapsed \gset lab_
\echo STEP colstat
SELECT json_build_object(
    'us', :lab_elapsed::bigint,
    'rows', reltuples::bigint,
    'pages', relpages,
    'present', EXISTS (SELECT FROM pg_stats WHERE schemaname='public' AND
                         tablename='acct' AND attname='ver' AND NOT inherited),
    'freq', (SELECT most_common_freqs[array_position(most_common_vals::text::int[],7)]::float8
             FROM pg_stats WHERE schemaname='public' AND tablename='acct'
             AND attname='ver' AND NOT inherited))
FROM pg_class WHERE oid = 'acct'::regclass;"""


def cells(stage):
    require(stage in STAGES,"schedule")
    pairs = [(473,127),(715,130)] if stage==CONTROL else [(u,n) for u in UPDATES for n in COUNTS[u]]
    return {f"u{u}v{n}{s}":(u,n,s) for u,n in pairs for s in STATS}


def template(stage):
    return "y1" if stage==CONTROL else "y"+stage[1:]


def inputs(stage):
    require(digest(Path(p.__file__).read_bytes())==PROBE,"probe.py")
    sql = {}
    for case,(u,v,s) in cells(stage).items():
        name,old = BASE[u]
        body = p.original()[template(stage)][name+"-pinned-live.sql"]
        first = f"mod((i-12)*719,1988)<{old} THEN 7".encode()
        require(body.count(first)==1 and body.count(b"ANALYZE acct;")==1 and
                body.count(f"FOR i IN 1..{u} LOOP".encode())==1,"template")
        require(sum(1 for i in range(1988) if i*719%1988<v-1)==v-1,"extra matches")
        query = body.replace(first,f"mod((i-12)*719,1988)<{v-1} THEN 7".encode())
        columns = "tenant, code, ver, pad" if s=="with" else "tenant, code, pad"
        sql[case+"-pinned-live.sql"] = query.replace(b"ANALYZE acct;",(COLUMNS%columns).encode())
    return {stage:sql}


def client(data,stage,job):
    case,arm,build,rep = job
    u,n,s = cells(stage)[case]
    old = BASE[u][0],arm,build,rep
    for row in w.check_rotate.client(data,template(stage),old):
        yield dict(row,stage=stage,case=case,updates=u,entries=n,stats=s)


def suite():
    return p.Followup(sys.modules[__name__],"rotate",client,None,64,188743680,
                      w.check_rotate.price.ADDED)


def projected(count,stats,pages,prior,tally,freq):
    """The patch compares a planner estimate with 128 before the actual scan."""
    require(type(prior) is int and prior>0 and type(pages) is int and pages>0 and
            type(tally) is int and tally==12000,"row and page counts")
    pop = round(tally/prior*pages)
    if stats=="with":
        require(type(freq) is float and isfinite(freq) and abs(freq*tally-count)<.001,
                "frequency of 7")
        return pop,freq*pop
    require(stats=="without" and freq is None,"unexpected statistics")
    return pop,None


def inspect(job,stage,host,bins):
    case,build = job["case"],job["build"]
    u,n,s = cells(stage)[case]
    require(job["binary_sha"]==bins[build] and job["cli_sha"]==bins["workbench"],"program hashes")
    steps = job["catalog"]["steps"]
    require(steps["rotate"]["cpus"]==host["cpus"] and steps["readstate"]["writer"],"workload")
    col = steps["colstat"]
    pages = steps["readstate"]["pages"]
    require(type(col["us"]) is int and 0<col["us"]<job["wall_s"]*1e6,"ANALYZE clock")
    require(col["pages"]==steps["readstate"]["prior_pages"]==steps["priorstate"]["prior_pages"]
            and col["present"] is (s=="with"),"column list or catalog pages")
    pop,est = projected(n,s,pages,col["pages"],col["rows"],col["freq"])
    forced = job["plans"]["hot_force_ver"]["Plan"]
    require(forced["Index Name"]=="acct_ver" and forced["Actual Loops"]==1 and
            forced["Actual Rows"]==1 and forced["Rows Removed by Filter"]==n-1,"forced V count")
    result = dict(stage=stage,case=case,updates=u,entries=n,stats=s,build=build,rep=job["rep"],
                  analyze_us=col["us"],catalog_rows=col["rows"],catalog_pages=col["pages"],
                  pages=pages,freq=col["freq"],est_rows=pop,est_count=est,
                  expected_pages=int(col["pages"]==189 and pages==PAGES[u]))
    return dict(result,**decisions(steps["rotate"],build,u,n,s,est))


def decisions(data,build,u,n,s,est):
    """Keep predictions in the sample even if they fail."""
    native = build in ("kpool","native")
    predict_veto = s=="with" and n>LAST[u]
    predict_v = n<=128 and not predict_veto
    verified = True
    agree = True
    plans = []
    calls = openings = picks = 0
    for group in data["groups"]:
        for worker in group["workers"]:
            for session in worker["sessions"]:
                observations = [r[0]["Plan"] for r in session["plans"]]
                if native:
                    continue
                for i in range(1,6):
                    a = observations[i]
                    if build=="kknown" and i in (3,4):
                        continue
                    if i in (2,4):
                        verified &= (a["Route"],a["First TIDs"],a["V TIDs"])==("U",1,-1)
                        continue
                    plans.append(a)
                    agree &= a["MCV veto"] is (est is not None and est>128)
                    verified &= (a["Route"]==("V" if predict_v else "U") and
                                 a["MCV veto"] is predict_veto and a["First TIDs"]==u+1)
                    if predict_v:
                        verified &= a["V TIDs"]==n
                    elif predict_veto:
                        verified &= a["V TIDs"]==-1
                    else:
                        verified &= (a["V TIDs"]==n and a["Decision"]=="abstain after V" or
                                     a["V TIDs"]==-1 and a["Decision"]=="recent negative evidence")
                if build=="kknown":
                    a = observations[-1]
                    calls += a["Choose 7"]
                    openings += a["Choose opens V 7"]
                    picks += 2*a["Replay opens V 7"]
                    verified &= a["Choose opens V 8"]==0 and a["Replay opens V 8"]==0
    require(len(plans)=={"native":0,"kpool":0,"kfixed":192,"kknown":128}[build],"warm plans")
    routes = {a["Route"] for a in plans}
    require(native or len(routes)==1,"one path on key 7")
    if build=="kknown":
        require(calls==46080 and 0<=picks<=openings<=calls,"live calls")
        verified &= picks==(calls if predict_v else 0)
        verified &= openings==(calls if predict_v else 0 if predict_veto else calls//32)
    return dict(path="U" if native else next(iter(routes)),plans=len(plans),
                vetoes=sum(a["MCV veto"] for a in plans),estimate_agrees=int(agree),
                live7=calls,open7=openings,choose7=picks,return7=openings-picks,
                predicted=int(verified))


def prices(rows,checks,stage):
    key = lambda r:(r["case"],r["mode"],r["build"],r["arm"],r["rep"],r["rotation"])
    values = {key(r):r["elapsed"] for r in rows}
    order = range(STAGES[stage][1])
    axes = cells(stage),w.study.MODES,BUILDS,"ABCD",order,range(4)
    require(len(values)==len(rows) and set(values)==set(product(*axes)),"blocks")
    require(len(checks)==len({(r["case"],r["build"],r["rep"]) for r in checks})
            ==len(cells(stage))*len(BUILDS)*len(order),"cluster counts")
    for case,(u,v,s) in cells(stage).items():
        group = [r for r in checks if r["case"]==case]
        require(len(group)==len(BUILDS)*len(order),"cluster group")
        charge = fmean(r["analyze_us"] for r in group)/100000
        for mix in w.study.MODES:
            def avg(b,a):
                return fmean(values[case,mix,b,a,i,j] for i,j in product(order,range(4)))
            means = {b:p.split(*(avg(b,a) for a in "ABCD")) for b in BUILDS}
            f = means["kfixed"]
            metrics = p.contrast(means)
            live = (f["B"]+f["D"])/2
            require(abs(f["A"]-live-metrics["within"])<1e-8 and
                    abs(metrics["gross"]-metrics["cost"]-metrics["net"])<1e-8,"accounting")
            yield dict(stage=stage,updates=u,entries=v,stats=s,mix=mix,
                       original=f["A"],live=live,native=(means["native"]["B"]+means["native"]["D"])/2,
                       analyze=charge,paid_live=live+charge,paid_within=metrics["within"]-charge,**metrics)


def show(checks):
    for r in checks:
        if r["build"]=="kknown" and not r["rep"]:
            print(r["case"],r["path"],r["vetoes"],"vetoes in",r["plans"],"plans,",
                  r["open7"],"openings in",r["live7"],"calls")
    total = sum(not all(r[k] for k in ("predicted","estimate_agrees","expected_pages"))
                for r in checks)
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
    count = 16 if stage==CONTROL else 128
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
