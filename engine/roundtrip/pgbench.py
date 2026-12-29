"""Time SELECT 1 on a private Linux cluster with one pgbench connection."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean
from tempfile import mkdtemp
import json
import math
import os
import re
import shutil
import subprocess as sp
import time

N = 10000
ORDER = (0,1,1,0,1,0,0,1)
SQL = "SELECT 1;\n"


def require(condition,message):
    if not condition:
        raise ValueError(message)


def parse(text):
    lines = text.splitlines()
    for entry in ("query mode: prepared","number of clients: 1","number of threads: 1",
                  f"number of transactions actually processed: {N}/{N}",
                  "number of failed transactions: 0 (0.000%)"):
        require(lines.count(entry)==1,entry)
    tps, = re.findall(r"^tps = ([0-9.]+) \(without initial connection time\)$",text,re.M)
    speed = float(tps)
    require(math.isfinite(speed) and speed>0,"invalid TPS")
    return 1e6/speed


def pinned(cmd,cpu,env,sql=""):
    allowed = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,{cpu})
        require(os.sched_getaffinity(0)=={cpu},"CPU mask")
        return sp.run(cmd,env=env,input=sql,text=True,stdout=sp.PIPE,
                      timeout=90,check=True).stdout
    finally:
        os.sched_setaffinity(0,allowed)


def series(bindir,env,server,other,reverse):
    postmaster = int((Path(env["PGHOST"])/"postmaster.pid").read_text().splitlines()[0])
    cmd = [bindir/"pgbench","-n","-M","prepared","-c","1","-j","1","-t",str(N),"-f","-",
           env["PGDATABASE"]]
    rows = []
    for i in ORDER:
        require(os.sched_getaffinity(postmaster)=={server},"postmaster mask")
        cpu = (server,other)[i^reverse]
        start = time.monotonic_ns()
        text = pinned(cmd,cpu,env,SQL)
        elapsed = time.monotonic_ns()-start
        parse(text)
        rows.append(dict(client=cpu,wall_ns=elapsed,report=text))
    return dict(server=server,other=other,reverse=reverse,rows=rows)


def rates(run):
    server,other = run["server"],run["other"]
    require(server!=other and min(server,other)>=0,"need two CPUs")
    require(run["reverse"] in (0,1) and len(run["rows"])==len(ORDER),"schedule")
    by = [[],[]]
    wall = [[],[]]
    for i,r in zip(ORDER,run["rows"]):
        k = i^run["reverse"]
        require(r["client"]==(server,other)[k] and type(r["wall_ns"]) is int and r["wall_ns"]>0,"client")
        by[k].append(parse(r["report"]))
        wall[k].append(r["wall_ns"]/(1000*N))
    return tuple(map(mean,by+wall))


def display(data):
    a,b = data
    require((a["server"],a["other"])==(b["other"],b["server"]) and
            [r["reverse"] for r in data]==[0,1],"server order")
    print("Server CPU   Same    Other   Other minus same   With startup, same    Other")
    for run in data:
        x,y,u,v = rates(run)
        print(f'{run["server"]:10d} {x:7.2f} {y:8.2f} {y-x:+18.2f} {u:22.2f} {v:8.2f}')
    print("All times in microseconds per completed SELECT.")


def local(bindir,pair):
    require(os.geteuid()!=0 and len(set(pair))==2 and set(pair)<=os.sched_getaffinity(0),
            "use an unprivileged user and two allowed Linux CPUs")
    home = Path(mkdtemp(prefix="pgbench-cpu-",dir="/tmp"))
    data = home/"data"
    env = dict(HOME=str(home),PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",PGHOST=str(data),
               PGDATABASE="postgres",PGUSER="lab",PGPORT="15633",PGCONNECT_TIMEOUT="3")
    result = []
    try:
        sp.run([bindir/"initdb","-D",data,"-U","lab","-A","trust","--no-sync","--no-locale"],
               env=env,stdout=sp.DEVNULL,check=True,timeout=90)
        with (data/"postgresql.conf").open("a") as f:
            f.write("\nlisten_addresses = ''\nunix_socket_directories = '.'\nport = 15633\n")
        ctl = [bindir/"pg_ctl","-D",data,"-w"]
        for i,cpu in enumerate(pair):
            pinned(ctl+["-l",home/"log","start"],cpu,env)
            try:
                result.append(series(bindir,env,cpu,pair[1-i],i))
            finally:
                sp.run(ctl+["-m","fast","stop"],env=env,stdout=sp.DEVNULL,check=True,timeout=90)
    finally:
        if not (data/"postmaster.pid").exists():
            shutil.rmtree(home)
        else:
            print("Kept",home)
    return result


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("bindir",type=Path,nargs="?")
    cli.add_argument("cpus",type=int,nargs="*")
    cli.add_argument("--save",type=Path)
    cli.add_argument("--check",type=Path)
    args = cli.parse_args()
    if args.check:
        require(not (args.save or args.bindir or args.cpus),"use --check alone")
        display(json.loads(args.check.read_bytes()))
    else:
        if not args.bindir or len(args.cpus) not in (0,2):
            cli.error("give a PostgreSQL bin directory and optionally two CPU numbers")
        if args.save and args.save.exists():
            cli.error("choose a new filename")
        cpus = args.cpus or sorted(os.sched_getaffinity(0))[:2]
        result = local(args.bindir.resolve(),cpus)
        if args.save:
            with args.save.open("x",encoding="utf-8") as file:
                file.write(json.dumps(result,indent=1)+"\n")
        display(result)
