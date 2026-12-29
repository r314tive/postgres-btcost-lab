"""Repeat SELECT 1 on four connections. Only an unprivileged Linux user and PostgreSQL are needed."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean
import json
import math
import os
import re
import shutil
import subprocess as sp
import tempfile
import time

SQL = "SELECT 1;\n"
TESTS = ((2,240),(4,240),(2,10000),(4,10000))


def require(ok,why):
    if not ok:
        raise ValueError(why)


def masks(cpus,e):
    shift = e%6
    part = sorted((cpus[shift:]+cpus[:shift])[:4])
    return (part,cpus) if e%2 else (cpus,part)


def order(e,n,wb):
    start = (e+2*(n==4)+int(wb))%4
    first = [TESTS[(start+i)%4] for i in (0,1,3,2)]
    return first+first[::-1]


def series(bindir,env,e,wb):
    cpus = sorted(os.sched_getaffinity(0))
    pid = int((Path(env["PGHOST"])/"postmaster.pid").read_text().splitlines()[0])
    rows = []
    for j,t in order(e,len(cpus),wb):
        require(os.sched_getaffinity(pid)==set(cpus)==os.sched_getaffinity(0),"CPU mask")
        cmd = [bindir/"pgbench","-n","-M","prepared","-c","4","-j",str(j),
               "-t",str(t),"-f","-",env["PGDATABASE"]]
        start = time.monotonic_ns()
        report = sp.run(cmd,input=SQL,stdout=sp.PIPE,text=True,env=env,check=True,timeout=90)
        elapsed = time.monotonic_ns()-start
        rows.append(dict(threads=j,calls=t,report=report.stdout,wall_ns=elapsed))
    data = dict(cpus=cpus,rows=rows)
    rates(data,cpus,e,wb)
    return data


def rates(data,cpus,e,wb):
    require(data["cpus"]==cpus and len(data["rows"])==8,"CPU list or length")
    result = {key:[] for key in TESTS}
    for r,(j,t) in zip(data["rows"],order(e,len(cpus),wb)):
        require((r["threads"],r["calls"])==(j,t),"order")
        report = r["report"]
        for line in ("transaction type: -","query mode: prepared","number of clients: 4",f"number of threads: {j}",
                     f"number of transactions per client: {t}",
                     f"number of transactions actually processed: {4*t}/{4*t}",
                     "number of failed transactions: 0 (0.000%)"):
            tag = line.split(":",1)[0]+":"
            require([v for v in report.splitlines() if v.startswith(tag)]==[line],line)
        require(len(re.findall(r"^tps =",report,re.M))==1,"TPS line")
        tps, = re.findall(r"^tps = ([0-9.]+) \(without initial connection time\)$",report,re.M)
        speed = float(tps)
        require(type(r["wall_ns"]) is int and math.isfinite(speed) and speed>0,"clock")
        wall = r["wall_ns"]/(4*t*1000)
        require(wall>=1e6/speed,"time outside command")
        result[j,t].append((1e6/speed,wall))
    return {key:tuple(map(mean,zip(*pairs))) for key,pairs in result.items()}


def empty(bindir,e):
    require(os.geteuid()!=0,"use a non-root account")
    home = Path(tempfile.mkdtemp(prefix="pgbench-four-",dir="/tmp"))
    d = home/"data"
    env = dict(HOME=str(home),PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",PGHOST=str(d),
               PGDATABASE="postgres",PGUSER="lab",PGPORT="15633",PGCONNECT_TIMEOUT="3")
    try:
        sp.run([bindir/"initdb","-D",d,"-U","lab","-A","trust","--no-sync","--no-locale"],
               env=env,stdout=sp.DEVNULL,check=True,timeout=90)
        with (d/"postgresql.conf").open("a") as file:
            file.write("\nlisten_addresses = ''\nunix_socket_directories = '.'\nport = 15633\n")
        ctl = [bindir/"pg_ctl","-D",d,"-w"]
        sp.run(ctl+["-l",home/"log","start"],env=env,stdout=sp.DEVNULL,check=True,timeout=90)
        try:
            return series(bindir,env,e,False)
        finally:
            sp.run(ctl+["-m","fast","stop"],env=env,stdout=sp.DEVNULL,check=True,timeout=90)
    finally:
        if not (d/"postmaster.pid").exists():
            shutil.rmtree(home)
        else:
            print("Kept",home)


def pinned(cpus,fn,*args):
    old = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,cpus)
        require(os.sched_getaffinity(0)==set(cpus),"affinity")
        return fn(*args)
    finally:
        os.sched_setaffinity(0,old)


def local(bindir):
    cpus = sorted(os.sched_getaffinity(0))[:6]
    require(len(cpus)==6,"need six available CPUs")
    return dict(cpus=cpus,runs=[pinned(mask,empty,bindir,e)
                                for e in range(6) for mask in masks(cpus,e)])


def display(data):
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPUs")
    require(len(data["runs"])==12,"need all twelve clusters")
    print("Run   CPUs   Calls/client     Two    Four   Two minus four   Including startup")
    for e in range(6):
        for i,mask in enumerate(masks(cpus,e)):
            values = rates(data["runs"][2*e+i],mask,e,False)
            for t in (240,10000):
                (a,x),(b,y) = (values[j,t] for j in (2,4))
                print(f"{e+1:3} {len(mask):6} {t:14} {a:7.2f} {b:7.2f} {a-b:+16.2f} {x-y:+19.2f}")
    print("Microseconds per completed SELECT. Negative means two threads finished sooner.")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("bindir",type=Path,nargs="?")
    cli.add_argument("--save",type=Path)
    cli.add_argument("--check",type=Path)
    cli.add_argument("--inside",type=int,help="internal Workbench invocation")
    args = cli.parse_args()
    if args.inside is not None:
        home = Path.home()
        host = Path(os.environ["PGHOST"]).resolve()
        require(host.is_relative_to(home/"tmp") and host.parents[3].name.startswith("bt-workbench-")
                and host.parts[-4:]==(".tmp","native","single","data")
                and os.environ["PGDATABASE"]=="btwork" and os.environ["PGPORT"]=="15633",
                "private Workbench socket")
        print(json.dumps(series(home/"b8/variants/native/bin",os.environ,args.inside,True),
                         separators=(",",":")))
    elif args.check:
        require(not (args.save or args.bindir),"use --check alone")
        display(json.loads(args.check.read_bytes()))
    else:
        if not args.bindir or (args.save and args.save.exists()):
            cli.error("give a bin directory and an unused output path")
        record = local(args.bindir.resolve())
        if args.save:
            with args.save.open("x",encoding="utf-8") as file:
                file.write(json.dumps(record,indent=1)+"\n")
        display(record)
