"""Run pgbench.py in s24 and on an empty cluster. Verify the saved reports offline."""
from argparse import ArgumentParser
from pathlib import Path
import json
import os
import shutil

import pgbench as bench
from pgbench import require

HERE = Path(__file__).resolve().parent


def inside(server,other,reverse):
    # psql starts this copy from the disposable directory.
    host = Path(os.environ["PGHOST"])
    home = Path.home()
    require(host.is_absolute() and host.resolve().is_relative_to(home/"tmp") and
            host.parts[-4:]==(".tmp","native","single","data") and
            host.parents[3].name.startswith("bt-workbench-"),"Workbench socket")
    require(os.environ["PGDATABASE"]=="btwork" and os.environ["PGPORT"]=="15633",
            "test database")
    require(os.sched_getaffinity(0)=={server},"inherited mask")
    report = bench.series(home/"b8/variants/native/bin",os.environ,server,other,reverse)
    print(json.dumps(report,separators=(",",":")))


def sql(study,server,other,reverse):
    body = study.frozen()["pcheck"]["s24-pinned-live.sql"]
    old = b'"$HOME/lab/conf/scale" '+study.command(1,0,0).encode()
    client = f'python3 -B "$HOME/lab/conf/bench_run.py" --inside {server} {other} {reverse}'
    require(body.count(old)==body.count(b"STEP scale")==1,"wire step")
    return body.replace(old,client.encode()).replace(b"STEP scale",b"STEP pgbench")


def configure_workbench():
    import driver
    import trial
    # run_signal.execute normally installs this parser. Here we call trial.run directly.
    driver.configure()
    trial.decode = driver.decode


def run(base,out):
    require(os.geteuid()!=0 and (base/"rules-built").is_file(),"use the lab installation")
    out.mkdir(mode=0o700)
    for name in ("b8","wb","pgworkbench"):
        (out/name).symlink_to(base/name)
    (out/"tmp").mkdir()
    conf = out/"lab/conf"
    conf.mkdir(parents=True)
    for name in ("bench_run.py","pgbench.py"):
        shutil.copyfile(HERE/name,conf/name)
    os.environ.update(HOME=str(out),TMPDIR=str(out/"tmp"))
    import turns
    import trial
    configure_workbench()
    allowed = os.sched_getaffinity(0)
    require(len(allowed)>=6,"need six CPUs for the full check")
    cpus = sorted(allowed)[:6]
    bindir = base/"b8/variants/native/bin"
    data = dict(server=trial.sha((bindir/"postgres").read_bytes()),
                workbench=trial.sha((base/"pgworkbench").read_bytes()),
                pgbench=trial.sha((bindir/"pgbench").read_bytes()),
                client=trial.sha((conf/"pgbench.py").read_bytes()),
                cpus=cpus,runs=[])
    for j in range(3):
        pair = cpus[2*j:2*j+2]
        r = {}
        for label in (("local","wb") if j==1 else ("wb","local")):
            print(pair,label,flush=True)
            if label=="local":
                items = bench.local(bindir,pair)
            else:
                items = []
                for i,server in enumerate(pair):
                    try:
                        os.sched_setaffinity(0,{server})
                        source = sql(turns.study,server,pair[1-i],i)
                        row = trial.run("s24","pinned-live","native",i,source,15633)
                    finally:
                        os.sched_setaffinity(0,allowed)
                    report = row["catalog"]["steps"]["pgbench"]
                    require(report["server"]==server and report["other"]==pair[1-i],"CPU pair")
                    bench.rates(report)
                    items.append(row)
            r[label] = items
            with (out/f"{j}-{label}.json").open("x") as f:
                json.dump(items,f)
        data["runs"].append(r)
    with (out/"pgbench_runs.json").open("x",encoding="utf-8") as file:
        file.write(json.dumps(data,sort_keys=True,indent=1)+"\n")
    return data


def check(data):
    import turns
    import trial
    built = json.loads((HERE.parent/"scaling/tables/binaries.json").read_bytes())
    require(data["client"]==trial.sha((HERE/"pgbench.py").read_bytes()),"pgbench client")
    cpus = data["cpus"]
    require(cpus==sorted(set(cpus)) and min(cpus)>=0 and len(cpus)==6,"CPU list")
    require(len(data["runs"])==3,"CPU pairs")
    config = trial.CONF
    if not config.endswith("unix_socket_directories='.'\n"):
        config += "unix_socket_directories='.'\n"
    print("Server Other   Setup      Same     Other    Extra   Full same   Full other")
    for j,item in enumerate(data["runs"]):
        pair = cpus[2*j:2*j+2]
        require(set(item)=={"local","wb"} and all(len(r)==2 for r in item.values()),"groups")
        for label in ("wb","local"):
            for i,r in enumerate(item[label]):
                if label=="wb":
                    wb = r["wb"]
                    require(wb["status"]=="passed" and wb["exit_code"]==0 and
                            wb["workload_spec"]=="sql/bt" and r["arm"]=="pinned-live" and
                            r["case"]=="s24" and r["build"]=="native" and r["rep"]==i and
                            r["postgres"]==trial.PG_REV and r["workbench"]==trial.WB_REV and
                            r["binary_sha"]==data["server"] and r["cli_sha"]==data["workbench"] and
                            r["config_sha"]==trial.sha(config.encode()) and
                            r["catalog"]["steps"]["readstate"]["writer"],"Workbench receipt")
                    source = sql(turns.study,pair[i],pair[1-i],i)
                    require(r["source_sha"]==trial.sha(source) and
                            r["script_sha"]==trial.sha(trial.wrap(source.decode()).encode()),"SQL")
                    require(r["result"]=={"pins":0,"keys":[[1,"7",7,"x"],[1,"8",8,"x"]]},
                            "fixture")
                    r = r["catalog"]["steps"]["pgbench"]
                require((r["server"],r["other"],r["reverse"])==(pair[i],pair[1-i],i),
                        "schedule")
                a,b,c,d = bench.rates(r)
                print(f"{pair[i]:6d} {pair[1-i]:5d}   {label:6}  {a:7.2f} {b:9.2f} "
                      f"{b-a:+8.2f} {c:11.2f} {d:12.2f}")
    print("Same PostgreSQL binary as the width test",data["server"]==built["native"])
    print("pgbench",data["pgbench"])


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--inside",nargs=3,type=int,help="internal Workbench invocation")
    group.add_argument("--run",type=Path,nargs=2,metavar=("RULES_RUN","NEW_RUN"))
    group.add_argument("--file",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    if args.inside:
        inside(*args.inside)
    elif args.run:
        check(run(*(p.resolve() for p in args.run)))
    else:
        source = args.file or HERE/"pgbench_runs.json"
        data = json.loads(source.read_bytes())
        if not args.file:
            native = json.loads((HERE.parent/"scaling/tables/binaries.json").read_bytes())["native"]
            require(data["server"]==native,"original server")
            platform = (HERE.parent/"rules/repeat/platform.txt").read_text().splitlines()
            require(data["workbench"]+"  pgworkbench" in platform,"original Workbench")
        check(data)
