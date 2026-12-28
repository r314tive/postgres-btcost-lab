"""Pack or verify the Workbench receipts for the B-tree signal study. No server needed."""
import argparse
import gzip
import json
from pathlib import Path
import math
import re
import fixtures
from trial import sha, require, PG_REV, WB_REV, wrap, CONF
from paired import measure, QUERIES, _decode
import run_signal
import freeze_signal
import proxy
import reinsert
import compact
import bench
import regress

HERE=Path(__file__).parent.resolve()
DEST=HERE/"evidence"
STAGES={
    "dev":(fixtures.dev,2912,2,["project","trace","seen","pulse"]),
    "refine":(fixtures.dev,2913,2,["project","guard"]),
    "controls":(fixtures.controls,2914,1,["project","guard"]),
    "hold":(fixtures.hold,2915,1,["project","trace","pulse","guard"]),
    "collision":(proxy.collision,2916,1,["project","trace","proxy","guard"]),
    "reinsert":(reinsert.cells,2918,2,["project","trace","guard","proxy"]),
    "repair":(compact.repair,2919,2,["project","compact"]),
    "fresh":(compact.fresh,2920,1,["project","compact"]),
    "timing":(bench.cells,2917,16,["project","pulse","proxy","guard","seen","compact"]),
    "confirm":(fixtures.controls,2921,1,["compact"]),
    "stretch":(regress.stretch,2922,1,["compact"]),
}


def read(blob):
    return json.loads(blob,object_pairs_hook=_decode)


def patch(k):
    if k=="project":
        return HERE.parent.parent/"snapshot/project.patch"
    if k=="seen":
        return HERE.parent/"patches/seen.patch"
    return HERE/"patches"/(k+".patch")


def check_row(r,job,stage,i,meta,sql):
    case,arm,build,rep=job
    tag=stage,i,job
    require([r[k] for k in ("case","arm","build","rep","stage","index")]==[*job,stage,i],tag)
    require(r["source_sha"]==sha(sql) and r["script_sha"]==sha(wrap(sql.decode()).encode()),tag)
    require(r["binary_sha"]==meta["binaries"][build] and r["config_sha"]==sha(CONF.encode()),tag)
    require(r["workbench"]==WB_REV and r["postgres"]==PG_REV,tag)
    w=r["wb"]
    require(w["workload_spec"]=="sql/bt" and w["workload_kind"]=="sql" and w["requires_postgres"] is True
            and w["status"]=="passed" and w["exit_code"]==0 and w["started_at"]<=w["finished_at"]
            and w["duration_ms"]>=0 and w["command"]==["$WORKBENCH/scripts/run_workload.sh","run",
            "$WORKBENCH/workloads/sql/bt.env"],tag)
    cat=r["catalog"]
    version=int(re.search(rb"EXECUTE bt_probe\('[^']+', (\d+)\)",sql)[1])
    require(cat["pin"]==int(arm.startswith("pinned-")) and cat["block"]==8192,tag)
    require(r["result"]=={"pins":0,"keys":[[1,"7",version,"x"],[1,"8",8,"x"]]},tag)
    require(set(r["plans"])==set(QUERIES) and ("prior" in cat)==(b"\\echo OBS prior" in sql),tag)
    if "prior" in cat:
        require(measure(cat["prior"]).shape=="U",tag)
    for k,p in r["plans"].items():
        m=measure(p)
        if "_force_" in k:
            require(m.shape in (("U","BU","OU") if k.endswith("_u") else ("V","BV","OV")),tag)
    ev=cat["events"]
    diag=[e["bench"] for e in ev if "bench" in e]
    if stage=="timing":
        require(len(diag)==2 and diag[0]["plans"]==4000 and diag[0]["planning"]>0
                and math.isfinite(diag[0]["planning"]) and "Index Scan using acct_" in diag[0]["first_line"],tag)
        require(len(diag[1]["passes"])==3,tag)
        for j,p in enumerate(diag[1]["passes"]):
            require(p["pass"]==j+1 and p["scans"]==p["fetched"]==16384
                    and p["returned"]==(32768 if j==0 else 16384) and math.isfinite(p["mean_us"])
                    and p["mean_us"]>0,tag)
    elif stage=="collision" or (stage=="stretch" and b"pg_stat_get_xact_idx_numscans" in sql):
        require(len(diag)==1 and set(diag[0])=={"blocks","hits","scans","returned","fetched"},tag)
    else:
        require(not diag,tag)
    scans=[e for e in ev if "leaves" in e]
    require(bool(scans)==(build=="trace"),tag)
    if build=="trace":
        for z in scans:
            require(all(type(z[k])==int and z[k]>=0 for k in run_signal.FIELDS),tag)
            require(z["marked"]<=z["covered"]<=z["dead"]<=z["candidates"] and
                    z["writes"]<=z["attempts"] and z["maxdead"]<=z["dead"],tag)
        if "prior" in cat:
            require(sum(e["label"]=="prior" and e["index"]=="acct_u" for e in scans)==1,tag)
            require(sum(e.get("label")=="prior" and "heap" in e for e in ev)==1,tag)
    else:
        require(len(diag)==len(ev),tag)


def check_stage(stage,meta,rows,binaries,replication=False):
    build_sql,seed,reps,builds=STAGES[stage]
    files=build_sql()
    jobs=run_signal.schedule(files,builds,seed,reps)
    require(meta["stage"]==stage and meta["seed"]==seed and meta["reps"]==reps and
            meta["builds"]==builds and meta["queue"]==jobs and len(rows)==len(jobs),stage+" jobs")
    require(meta["sql"]=={k:sha(s) for k,s in files.items()},stage+" SQL")
    require(meta["code"]=={"trial.py":sha((HERE.parent/"trial.py").read_bytes()),
                            "run_signal.py":sha((HERE/"run_signal.py").read_bytes())},stage+" runner")
    require(meta["patches"]=={k:sha(patch(k).read_bytes()) for k in set(builds)|{"project"}},stage+" patches")
    require(set(meta["binaries"])==set(builds),stage+" binary set")
    for v,h in meta["binaries"].items():
        require(re.fullmatch(r"[a-f0-9]{64}",h) and binaries.setdefault(v,h)==h,v)
    require(len(binaries)==len(set(binaries.values())),stage+" duplicate binary")
    refs={(r["case"],r["arm"],r["rep"]):r for r in rows if r["build"]=="project"}
    for i,(job,r) in enumerate(zip(jobs,rows)):
        case,arm,v,j=job
        check_row(r,job,stage,i,meta,files[f"{case}-{arm}.sql"])
        if stage in ("stretch","confirm"):
            continue
        ref=refs[case,arm,j]
        require(ref["script_sha"]==r["script_sha"] and ref["result"]==r["result"],job)
        if v=="trace":
            require(all(measure(r["plans"][k])==measure(ref["plans"][k]) for k in QUERIES),job)
            if "prior" in r["catalog"]:
                require(measure(ref["catalog"]["prior"])==measure(r["catalog"]["prior"]),job)
    if stage in ("hold","fresh"):
        f=read((HERE/("freeze.json" if stage=="hold" else "compact-freeze.json")).read_bytes())
        if replication:
            # A different toolchain can produce different bytes. Keep the actual local
            # build IDs identical across stages, without editing the original manifest.
            f["binaries"]=meta["binaries"]
        require(f["sql"]==meta["sql"] and f["binaries"]==meta["binaries"],stage+" freeze")
        if stage=="hold":
            require(dict(freeze_signal.inputs(),binaries=meta["binaries"])==f,"freeze changed")
        else:
            require(f["fixtures"]==compact.params(f["seed"]) and f["seed"]==940127 and
                    all(sha((HERE/k).read_bytes())==v for k,v in f["code"].items()),"second freeze")


def checksums(directory):
    return "".join(sha(p.read_bytes())+"  "+p.name+"\n" for p in sorted(directory.iterdir())
                   if p.is_file() and p.name!="SHA256SUMS").encode()


def pack(source,stage,dest=DEST):
    d=source/"results"/stage
    raw=(d/"schedule.json").read_bytes()
    require((d/"complete").read_text().strip()==sha(raw),stage+" incomplete")
    blob=b"".join(p.read_bytes() for p in sorted(d.glob("[0-9][0-9][0-9][0-9].json")))
    require(blob==(source/(stage+".jsonl")).read_bytes(),stage+" rollup")
    require(not re.search(rb"(?i)password|authorization|/home/|/tmp/|[A-Z]:[\\/]|@gmail|\.pem\b|\.ssh/",blob),
            "machine specific data")
    check_stage(stage,read(raw),[read(s) for s in blob.splitlines()],{})
    dest.mkdir(exist_ok=True)
    for ext,body in [(".json",raw),(".jsonl.gz",gzip.compress(blob,mtime=0))]:
        target=dest/(stage+ext)
        if target.exists():
            require(gzip.decompress(target.read_bytes())==blob if ext.endswith(".gz")
                    else target.read_bytes()==body, "changed existing archive")
        else:
            target.write_bytes(body)
    (dest/"SHA256SUMS").write_bytes(checksums(dest))


def verify(directory=DEST,complete=True):
    require((directory/"SHA256SUMS").read_bytes()==checksums(directory),"archived checksums")
    data={}
    binaries={}
    cli=set()
    for path in sorted(directory.glob("*.jsonl.gz")):
        name=path.name.split(".")[0]
        meta=read((directory/(name+".json")).read_bytes())
        rows=[read(s) for s in gzip.decompress(path.read_bytes()).splitlines()]
        check_stage(name,meta,rows,binaries)
        cli.update(r["cli_sha"] for r in rows)
        data[name]=rows
    if complete:
        require(set(data)==set(STAGES),"missing stage")
        for stage,parents in [("confirm",["controls"]),("stretch",["hold","collision"])]:
            baseline={(r["case"],r["arm"],r["rep"]):r for k in parents
                      for r in data[k] if r["build"]=="project"}
            require(len(data[stage])==len(baseline),stage+" size")
            for r in data[stage]:
                ref=baseline[r["case"],r["arm"],r["rep"]]
                require(ref["script_sha"]==r["script_sha"] and ref["result"]==r["result"],stage+" pairs")
    require(len(cli)==1 and re.fullmatch(r"[0-9a-f]{64}",next(iter(cli))),"Workbench CLI drift")
    return data


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect",type=Path)
    cli.add_argument("--stages",nargs="+",choices=STAGES,default=list(STAGES))
    args=cli.parse_args()
    if args.collect:
        for st in args.stages:
            pack(args.collect,st)
    data=verify(complete=not args.collect)
    for k,rows in data.items():
        print(k,len(rows),"loads",sum(6+int("prior" in r["catalog"]) for r in rows),"plans")
