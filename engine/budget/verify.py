"""Rebuild schedules, re-hash SQL, audit paired plans and compress complete receipts."""
from pathlib import Path
import gzip
import json
import re
import sys
import workloads as w
import variants
import trial
import run_signal
from trial import sha,require
from paired import measure,_decode

HERE=Path(__file__).resolve().parent
DATA=HERE/"evidence"
CONF=trial.CONF+"unix_socket_directories='.'\n"
SCENARIOS={
    "cut":(w.cut,73452,1,"project compact ten eight xid six four packed three two one zero"),
    "duel":(w.race,73453,2,"project compact ten six three"),
    "classic":(w.classic,73454,1,"project six three"),
    "gate":(w.race,73455,1,"project extent horizon lease leasesmall"),
    "stress":(w.stress,73456,2,"project compact ten six three tiny lease leasesmall"),
    "bridge":(w.classic,73457,1,"compact ten"),
    "repair":(w.repair,73458,1,"project holdten early earlyoid"),
    "twins":(w.twins,73459,2,"project compact ten holdten early earlyoid"),
    "detail":(w.twins,73460,1,"project probe"),
    "fit":(w.fit,73461,1,"project fit fitten")}
SIZES=dict(variants.SIZES,project=0,compact=12,extent=6,horizon=6,lease=6,leasesmall=3,tiny=2,
           holdten=10,early=8,earlyoid=4,probe=12,fit=4,fitten=10)
READERS=["hot","cold"]

def read(blob):
    return json.loads(blob,object_pairs_hook=_decode)

def path(v):
    if v=="project":return variants.PROJECT
    if v=="compact":return variants.COMPACT
    return HERE/"patches"/(v+".patch")

def probes(r):
    cat=r["catalog"]
    steps=cat["steps"]
    plans=r["plans"]
    labels=["warm"] if "warm" in steps else []
    repeats=sorted(k for k in steps if k.startswith("again"))
    labels+=(repeats+["hot"] if r["case"]=="same" else ["hot"]+repeats)
    labels+=["cold"]
    return {k:plans[k] if k in READERS else steps[k] for k in labels}

def previous(r):
    cat=r["catalog"]
    return cat.get("prior",cat["steps"].get("other"))

def check_record(r,job,stage,i,sql,meta):
    case,arm,v,rep=job
    tag=stage,i,job
    require([r[k] for k in ("case","arm","build","rep","stage","index")]==[*job,stage,i],tag)
    require(r["source_sha"]==sha(sql) and r["script_sha"]==sha(trial.wrap(sql.decode()).encode()),tag)
    require(r["binary_sha"]==meta["binaries"][v] and r["config_sha"]==sha(CONF.encode()),tag)
    require((r["postgres"],r["workbench"])==(trial.PG_REV,trial.WB_REV),tag)
    receipt=r["wb"]
    require(receipt["status"]=="passed" and receipt["exit_code"]==0 and receipt["requires_postgres"]
        and receipt["workload_kind"]=="sql" and receipt["workload_spec"]=="sql/bt"
        and receipt["duration_ms"]>=0 and receipt["started_at"]<=receipt["finished_at"]
        and receipt["command"]==["$WORKBENCH/scripts/run_workload.sh","run","$WORKBENCH/workloads/sql/bt.env"],tag)
    hot=int(re.search(rb"EXECUTE bt_probe\('[^']+', (\d+)\)",sql)[1])
    require(r["result"]=={"pins":0,"keys":[[1,"7",hot,"x"],[1,"8",8,"x"]]},tag)
    c=r["catalog"]
    require(c["pin"]==int(arm.startswith("pinned-")) and c["block"]==8192,tag)
    require(set(r["plans"])==set(trial.LABELS) and ("prior" in c)==(b"\\echo OBS prior" in sql),tag)
    z=c["steps"]
    require(set(z)==set(re.findall(r"\\echo STEP (\w+)",sql.decode())),tag)
    if "prior" in c:require(measure(c["prior"]).shape=="U",tag)
    if "other" in z:require(trial.indexes(z["other"]["Plan"])==["other_u"],tag)
    for k,plan in r["plans"].items():
        measure(plan)
        if "_force_" in k:
            require(trial.indexes(plan["Plan"])==["acct_"+k.split("_force_")[1]],tag)
    for p in probes(r).values():measure(p)
    g=c["generations"]
    if b"force_generic_plan" in sql:
        n=len(probes(r))
        require(len(g)==n+4 and g[-4:]==[[1,1],[1,2]]*2,tag)
        require([v[1] for v in g[:n]]==list(range(1,n+1)) and g[0][0]==1,tag)
        require(all(a[0]<=b[0]<=a[0]+1 for a,b in zip(g[:n-1],g[1:n])),tag)
        if arm=="pinned-discard":require(g[1][0]==2,tag)
    elif b"force_custom_plan" in sql:
        require(not g,tag)
    if "readstate" in z:
        a,b=z["priorstate"],z["readstate"]
        pending=case in ("live","repeat","same","otherkey","refreshed")
        require(a["writer"]==((pending or case.startswith("stale")) and arm=="pinned-before") and b["writer"]==pending,tag)
        require(a["oid"]==b["oid"] and a["pages"]<=b["pages"],tag)
        if case in ("live","repeat","off","same"):
            require(b["dead"]==b["updates"]==1199,tag)
        if case=="off":
            require(a["xmax"]!=b["xmax"],tag)
        if case=="committed":
            require(b["updates"]==2398,tag)
    if case in ("low","medium","high"):
        oid=int(z["priorstate"]["oid"])-16384
        require({"low":0<=oid<=31,"medium":31<oid<=8191,"high":oid>8191}[case],tag)
    if stage=="detail":
        if v=="project":require(not c["accepted"],tag)
        if v=="probe" and c["accepted"]:
            for event in c["accepted"]:
                require(event["count"]==event["table_dead"]==event["updated"]-event["hot"] and
                    event["deleted"]==0 and event["oid"]==int(z["priorstate"]["oid"]) and
                    event["xmax"]==int(z["readstate"]["xmax"]),tag)

def check_stage(stage,meta,rows,binaries,original=True):
    make,seed,reps,names=SCENARIOS[stage]
    files=make()
    builds=names.split()
    jobs=run_signal.schedule(files,builds,seed,reps)
    require(meta["stage"]==stage and meta["seed"]==seed and meta["reps"]==reps and
            meta["builds"]==builds and jobs==meta["queue"] and len(rows)==len(jobs),stage+" jobs")
    require(meta["sql"]=={k:sha(s) for k,s in files.items()},stage+" SQL")
    paths=[HERE.parent/"trial.py",HERE.parent/"signal/run_signal.py",HERE/"driver.py"]
    if stage=="detail":paths.append(HERE/"detail.py")
    require(meta["code"]=={p.name:sha(p.read_bytes()) for p in paths},stage+" runner")
    require(meta["patches"]=={v:sha(path(v).read_bytes()) for v in set(builds)|{"project"}},stage+" patches")
    require(set(meta["binaries"])==set(builds),stage)
    arch=read((HERE/"builds.json").read_bytes())
    for v,h in meta["binaries"].items():
        require(re.fullmatch(r"[a-f0-9]{64}",h) and binaries.setdefault(v,h)==h,v)
        if original:require(h==arch[v]["binary"] and sum(arch[v]["symbols"].values())==SIZES[v],v)
    require(len(binaries)==len(set(binaries.values())),stage+" duplicate binary")
    pairs={}
    for i,(job,r) in enumerate(zip(jobs,rows)):
        case,arm,v,rep=job
        check_record(r,job,stage,i,files[case+"-"+arm+".sql"],meta)
        pairs.setdefault((case,arm,rep),{})[v]=r
    for p in pairs.values():
        require(set(p)==set(builds),stage)
        for r in p.values():
            require(r["result"]==p[builds[0]]["result"] and
                list(probes(r))==list(probes(p[builds[0]])),stage)

def raw(d):
    body=(d/"schedule.json").read_bytes()
    require((d/"complete").read_text().strip()==sha(body),d.name)
    blobs=[f.read_bytes() for f in sorted(d.glob("[0-9][0-9][0-9][0-9].json"))]
    return body,b"".join(blobs)

def verify(source=None,stages=SCENARIOS,pack=False,original=True):
    bins={}
    out={}
    hashes={}
    cli=set()
    for stage in stages:
        if source:
            manifest,blob=raw(Path(source)/stage)
        else:
            manifest=(DATA/(stage+".json")).read_bytes()
            blob=gzip.decompress((DATA/(stage+".jsonl.gz")).read_bytes())
        meta=read(manifest)
        rows=[read(b) for b in blob.splitlines()]
        check_stage(stage,meta,rows,bins,original)
        cli.update(r["cli_sha"] for r in rows)
        out[stage]=rows
        if pack:
            DATA.mkdir(exist_ok=True)
            (DATA/(stage+".json")).write_bytes(manifest)
            (DATA/(stage+".jsonl.gz")).write_bytes(gzip.compress(blob,mtime=0))
        if not source or pack:
            for tail in (".json",".jsonl.gz"):
                f=DATA/(stage+tail)
                hashes[f.name]=sha(f.read_bytes())
    require(len(cli)==1,"CLI changed")
    if len(stages)==len(SCENARIOS) and (not source or pack):
        for f in ("builds.json","core.tap","patches/cache.patch","build.sh","ten-on-postgres.patch"):
            hashes["../"+f]=sha((HERE/f).read_bytes())
        checksum="".join(hashes[k]+"  "+k+"\n" for k in sorted(hashes)).encode()
        if pack:(DATA/"SHA256SUMS").write_bytes(checksum)
        require(checksum==(DATA/"SHA256SUMS").read_bytes(),"archive checksum")
        require(set(bins)==set(SIZES),"missing build")
    return out

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--pack":
        allrows=verify(sys.argv[2],pack=True)
    else:
        allrows=verify()
    print("Verified", {k:len(v) for k,v in allrows.items()})
