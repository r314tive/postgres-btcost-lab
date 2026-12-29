"""Run or check the four-connection pgbench experiment, including Workbench."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import hashlib
import io
import json
import os
import shutil
import sys

import threads as bench
from threads import require

HERE = Path(__file__).resolve().parent
ROUND = HERE.parent/"roundtrip"
sys.path.insert(0,str(ROUND))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jobs(cpus,pilot):
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPU list")
    if pilot:
        for wb in (True,False):
            yield 6,cpus[:4],wb
        return
    for e in range(6):
        for mask in bench.masks(cpus,e):
            first = e%2==0
            for wb in (first,not first):
                yield e,mask,wb


def sql(e):
    import turns
    source = turns.study.frozen()["pcheck"]["s24-pinned-live.sql"]
    old = b'"$HOME/lab/conf/scale" '+turns.study.command(1,0,0).encode()
    client = f'python3 -B "$HOME/lab/conf/threads.py" --inside {e}'
    require(source.count(old)==source.count(b"STEP scale")==1,"wire step")
    return source.replace(old,client.encode()).replace(b"STEP scale",b"STEP threads")


def validate(row,job,meta):
    import turns
    import trial
    e,mask,wb = job
    require((row["epoch"],row["setup"])==(e,"wb" if wb else "empty"),"job")
    r = row["report"]
    if wb:
        cmd = sql(e)
        conf = trial.CONF
        if not conf.endswith("unix_socket_directories='.'\n"):
            conf += "unix_socket_directories='.'\n"
        require(r["wb"]["status"]=="passed" and r["wb"]["exit_code"]==0 and
                r["wb"]["workload_spec"]=="sql/bt" and r["arm"]=="pinned-live" and
                r["case"]=="s24" and r["build"]=="native" and r["rep"]==e and
                r["postgres"]==trial.PG_REV and r["workbench"]==trial.WB_REV and
                r["binary_sha"]==meta["server"] and r["cli_sha"]==meta["workbench"] and
                r["config_sha"]==trial.sha(conf.encode()) and
                r["source_sha"]==trial.sha(cmd) and
                r["script_sha"]==trial.sha(trial.wrap(cmd.decode()).encode()) and
                r["catalog"]["steps"]["readstate"]["writer"],"Workbench receipt")
        require(r["result"]=={"pins":0,"keys":[[1,"7",7,"x"],[1,"8",8,"x"]]},"fixture")
        r = r["catalog"]["steps"]["threads"]
    return bench.rates(r,mask,e,wb)


def run(base,out,pilot):
    require(os.geteuid()!=0 and (base/"rules-built").is_file(),"use the lab installation")
    out.mkdir(mode=0o700)
    for name in ("b8","wb","pgworkbench"):
        (out/name).symlink_to(base/name)
    (out/"tmp").mkdir()
    conf = out/"lab/conf"
    conf.mkdir(parents=True)
    shutil.copyfile(HERE/"threads.py",conf/"threads.py")
    os.environ.update(HOME=str(out),TMPDIR=str(out/"tmp"))
    import turns
    import trial
    import bench_run
    bench_run.configure_workbench()
    cpus = sorted(os.sched_getaffinity(0))[:6]
    bindir = base/"b8/variants/native/bin"
    data = dict(cpus=cpus,pilot=pilot,server=digest(bindir/"postgres"),
                pgbench=digest(bindir/"pgbench"),workbench=digest(base/"pgworkbench"),
                client=digest(conf/"threads.py"),runs=[])
    for i,job in enumerate(jobs(cpus,pilot)):
        e,mask,wb = job
        name = "wb" if wb else "empty"
        print(i,mask,name,flush=True)
        if wb:
            result = bench.pinned(mask,trial.run,"s24","pinned-live","native",e,sql(e),15633)
        else:
            result = bench.pinned(mask,bench.empty,bindir,e)
        row = dict(epoch=e,setup=name,report=result)
        with (out/f"{i:02}.json").open("x") as f:
            json.dump(row,f)
        validate(row,job,data)
        data["runs"].append(row)
    with (out/"threads.json").open("x",encoding="utf-8") as file:
        file.write(json.dumps(data,sort_keys=True,indent=1)+"\n")
    return data


def check(data,pilot):
    require(data["pilot"] is pilot and data["client"]==digest(HERE/"threads.py"),"client")
    schedule = list(jobs(data["cpus"],pilot))
    require(len(schedule)==len(data["runs"])==(2 if pilot else 24),"cluster count")
    result = {}
    for job,row in zip(schedule,data["runs"]):
        e,mask,wb = job
        result[e,len(mask),row["setup"]] = validate(row,job,data)
    require(len(result)==len(schedule),"missing cluster")
    print(f"Verified {len(schedule)} clusters, {len(schedule)*8} pgbench reports, "
          f"{len(schedule)*16*(240+10000)} calls")
    return result


def compare(values):
    import turns  # use the same scaling modules as validate
    from estimate import columns,mean,subtract
    for setup in ("wb","empty"):
        for t in (240,10000):
            for i,kind in enumerate(("pgbench","command")):
                differences = {}
                for n in (6,4):
                    def cost(j):
                        return tuple(values[e,n,setup][j,t][i] for e in range(6))
                    x,y = cost(2),cost(4)
                    d = differences[n] = subtract(x,y)
                    yield dict(setup=setup,calls=t,timer=kind,cpus=n,two=mean(x),four=mean(y),
                               **columns("extra",d),**{f"e{e+1}":v for e,v in enumerate(d)})
                d = subtract(differences[4],differences[6])
                yield dict(setup=setup,calls=t,timer=kind,cpus="4 minus 6",two=None,four=None,
                           **columns("extra",d),**{f"e{e+1}":v for e,v in enumerate(d)})


def table(values):
    data = list(compare(values))
    file = io.StringIO()
    writer = csv.DictWriter(file,data[0].keys(),lineterminator="\n")
    writer.writeheader()
    for row in data:
        writer.writerow({k:f"{v:.8f}" if isinstance(v,float) else v for k,v in row.items()})
    return file.getvalue().encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--run",type=Path,nargs=2,metavar=("RULES_RUN","NEW_RUN"))
    source.add_argument("--file",type=Path)
    cli.add_argument("--pilot",action="store_true")
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    if args.run or args.file:
        if args.run:
            record = run(*(f.resolve() for f in args.run),args.pilot)
        else:
            record = json.loads(args.file.read_bytes())
        checked = check(record,args.pilot)
        if args.out:
            require(not args.pilot,"controls only")
            with args.out.open("xb") as file:
                file.write(table(checked))
    else:
        require(not args.pilot and not args.out,"give --file or --run")
        prior = json.loads((ROUND/"pgbench_runs.json").read_bytes())
        for pilot,name in ((True,"threads-pilot.json"),(False,"threads.json")):
            data = json.loads((HERE/name).read_bytes())
            require(all(data[k]==prior[k] for k in ("server","pgbench","workbench","cpus")),
                    "different binaries or CPU list")
            checked = check(data,pilot)
        require(table(checked)==(HERE/"threads.csv").read_bytes(),"different table")
        print("Matched the two thread counts and the single-connection binaries")
