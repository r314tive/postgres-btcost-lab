"""Run one or more Linux Workbench schedules in a new private directory."""
from argparse import ArgumentParser
from pathlib import Path
import json
import os
import re
import shutil
import subprocess as sp
import sys
import time

import workload as w
import machine
from workload import require, digest, records


def write_json(path,doc):
    with path.open("x",encoding="ascii") as f:
        f.write(json.dumps(doc,sort_keys=True,indent=1)+"\n")


def binaries(root):
    paths = {b:root/"b8/variants"/b/"bin/postgres" for b in w.SERVERS}
    paths.update(workbench=root/"pgworkbench",pgbench=root/"b8/variants/native/bin/pgbench",
                 libpq=root/"b8/inst/lib/libpq.so",
                 place=root/"lab/conf/place",rotate=root/"lab/conf/rotate")
    result = {k:digest(f.read_bytes()) for k,f in paths.items()}
    require(len(set(result.values()))==len(paths),"identical executables")
    return result


def setup(base,price,root):
    require((base/"rules-built").is_file() and (price/"lab/results/qcheck/complete").is_file(),
            "need the rules build and the price controls")
    require((price/"b8/variants/kfixed").samefile(base/"b8/variants/kfixed"),"different rules build")
    socket = root/"tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
    require(re.fullmatch(r"/[a-zA-Z0-9_./-]+",str(root)) and len(str(socket))<108,"use a short path")
    require((base/"lab/conf/wire.c").read_bytes()==w.WIRE,"wire.c")
    root.mkdir(mode=0o700)
    for name in ("tmp","lab","lab/conf","lab/patches","b8","b8/variants","samples"):
        (root/name).mkdir()
    for name in ("wb","pgworkbench","b8/inst"):
        (root/name).symlink_to(base/name)
    for b in (*w.SERVERS,"project"):
        source = price if b=="kknown" else base
        if b!="project":
            name = Path("b8/variants")/b
            (root/name).symlink_to(source/name)
        patch = Path("lab/patches")/(b+".patch")
        shutil.copyfile(source/patch,root/patch)
    for path in ("lab/driver.py","lab/trial.py","lab/run_signal.py","lab/conf/wire.c"):
        shutil.copyfile(base/path,root/path)
    pg = base/"b8/inst"
    for runner in w.suites():
        client = "lab/conf/"+runner.name
        code = runner.fixture.program()
        (root/(client+".c")).write_bytes(code)
        sp.run(["cc","-O2","-Wall","-Wextra","-Werror","-std=c99","-I"+str(pg/"include"),
                '-DWIRE_SOURCE="'+digest(w.WIRE+code)+'"',client+".c","-L"+str(pg/"lib"),
                "-Wl,-rpath,"+str(pg/"lib"),"-lpq","-o",client],cwd=root,check=True)
        runner.fixture.write(root/"lab")
    return binaries(root)


def exercise(root,round_id,host,bins):
    lab = root/"lab"
    out = root/"samples"/round_id
    out.mkdir()
    write_json(out/"machine.json",host)
    write_json(out/"binaries.json",bins)
    env = dict(PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",HOME=str(root),TMPDIR=str(root/"tmp"))
    times = {}
    for run,stage,sql in w.parts(round_id):
        seed,reps,builds = run.fixture.STAGES[stage]
        require(not (lab/"pause").exists(),"paused")
        print("BEGIN",stage,flush=True)
        start = time.monotonic_ns()
        sp.run([sys.executable,"-B","lab/driver.py",stage,str(seed),str(reps),"15633",*builds],
               cwd=root,env=env,check=True)
        times[stage] = time.monotonic_ns()-start
        print("END",stage,flush=True)
        run.checked(lab,sql)
        records.pack(lab,out/(stage+".tar.gz"),sql,run.fixture.STAGES)
    print("BEGIN pgbench",flush=True)
    start = time.monotonic_ns()
    report = w.pgbench.local(root/"b8/variants/native/bin",host["cpus"][:2])
    times["pgbench"] = time.monotonic_ns()-start
    print("END pgbench",flush=True)
    w.pgbench.display(report)
    write_json(out/"pgbench.json",report)
    write_json(out/"wall_ns.json",times)
    require(binaries(root)==bins,"program changed during schedule")
    require(machine.inventory(host["kind"],host["cpus"])==host and
            sorted(os.sched_getaffinity(0))==host["cpus"],"host changed during schedule")
    write_json(out/"files.json",{f.name:digest(f.read_bytes()) for f in out.iterdir()})
    print("Saved round",round_id,flush=True)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("rules",type=Path)
    cli.add_argument("price",type=Path)
    cli.add_argument("new_run",type=Path)
    cli.add_argument("--round",choices=["all",*w.ROUNDS],default="check",dest="which")
    cli.add_argument("--cpus",help="six Linux CPU numbers, e.g. 0,2,4,6,8,10")
    cli.add_argument("--kind",choices=machine.KINDS,default="unknown",
                     help="operator statement, never inferred from a missing VM flag")
    args = cli.parse_args()
    require(__debug__,"run without -O")
    os.umask(0o077)
    host = machine.prepare(args.kind,args.cpus)
    print("Operator label",args.kind,"VM or container hints",machine.hints(host),"CPUs",host["cpus"],flush=True)
    root = args.new_run.resolve()
    bins = setup(args.rules.resolve(),args.price.resolve(),root)
    for k in (w.ROUNDS if args.which=="all" else (args.which,)):
        exercise(root,k,host,bins)


if __name__=="__main__":
    main()
