"""Move two idle-priority loops around pgbench on a spare Linux machine."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import importlib.util
import json
import os
import platform
import select
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
READER = "bd1616596dc91c6af45384536383ffac337183a74f3335c0e6c050cac9fdafa5"
LABELS = ("Same","Apart","Spare","Client","Server","Both")


def require(ok,why):
    if not ok:
        raise ValueError(why)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reader():
    # Allow a two-file copy or a full checkout. Use the same initialization,
    # server restarts, pinning and pgbench parser as the earlier experiment.
    path = HERE/"pgbench.py"
    if not path.exists():
        path = HERE.parent.parent/"roundtrip/pgbench.py"
    require(digest(path)==READER,"expected the original pgbench.py")
    spec = importlib.util.spec_from_file_location("local_pgbench",path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def matrix(reverse):
    keys = [LABELS[(j+i)%6] for i in range(6) for j in (0,1,5,2,4,3)]
    return keys[::-1] if reverse else keys


def masks(name,server,client,x,y):
    return {"Same":[],"Apart":[],"Spare":[x,y],"Client":[client,y],
            "Server":[x,server],"Both":[client,server]}[name]


def spin(cpu,parent,fd):
    # The unprivileged child can only use one CPU. Stop it even if the driver dies.
    signal.signal(signal.SIGTERM,signal.SIG_DFL)
    signal.signal(signal.SIGALRM,signal.SIG_DFL)
    signal.alarm(30)
    os.sched_setaffinity(0,{cpu})
    os.sched_setscheduler(0,os.SCHED_IDLE,os.sched_param(0))
    os.write(fd,b"!")
    os.close(fd)
    while os.getppid()==parent:
        for _ in range(50000):
            pass
    os._exit(5)


def begin(cpu):
    read,write = os.pipe()
    parent = os.getpid()
    try:
        pid = os.fork()
        if pid==0:
            try:
                os.close(read)
                spin(cpu,parent,write)
            finally:
                os._exit(3)
    except BaseException:
        os.close(read)
        raise
    finally:
        os.close(write)
    return pid,read


def allowed(pid,cpu):
    observed = [*sorted(os.sched_getaffinity(pid)),os.sched_getscheduler(pid)]
    require(observed==[cpu,os.SCHED_IDLE],"loop affinity or policy")
    return observed


def block(cpus,call):
    jobs,charges = [],[]
    samples = {}
    opened = time.monotonic_ns()
    try:
        for cpu in cpus:
            pid,fd = begin(cpu)
            jobs.append((pid,cpu))
            try:
                require(select.select([fd],[],[],5)[0] and os.read(fd,1)==b"!","loop startup")
            finally:
                os.close(fd)
            samples[pid] = [allowed(pid,cpu)]
        time.sleep(.003)
        start = time.monotonic_ns()
        output = call()
        stop = time.monotonic_ns()
        for pid,cpu in jobs:
            samples[pid].append(allowed(pid,cpu))
    finally:
        for pid,cpu in jobs:
            try:
                os.kill(pid,signal.SIGTERM)
            except ProcessLookupError:
                pass
        for pid,cpu in jobs:
            _,status,u = os.wait4(pid,0)
            charges.append(dict(cpu=cpu,observed=samples.get(pid),exit=os.waitstatus_to_exitcode(status),
                                cpu_us=round(1e6*(u.ru_utime+u.ru_stime))))
    closed = time.monotonic_ns()
    return dict(loops=charges,window_ns=closed-opened,wall_ns=stop-start,report=output)


def launch(binpath,cpus,p):
    require(sys.platform=="linux" and os.geteuid()!=0,"use a non-root Linux account")
    require(len(cpus)==len(set(cpus))==4 and set(cpus)<=os.sched_getaffinity(0),
            "give four distinct allowed CPUs")
    require(os.SCHED_IDLE==5 and int(signal.SIGTERM)==15,"unexpected policy or signal")
    options = [s for s in Path("/proc/cmdline").read_text().split() if s.startswith("idle=")]
    require(len(options)<=1,"multiple idle options")
    server_bin = binpath/"postgres"
    client_bin = binpath/"pgbench"
    programs = dict(native=digest(server_bin),pgbench=digest(client_bin))
    x,y = cpus[2:]

    def series(bindir,env,server,client,reverse):
        postmaster = int((Path(env["PGHOST"])/"postmaster.pid").read_text().splitlines()[0])
        cmd = [client_bin,"-n","-M","prepared","-c","1","-j","1","-t",str(p.N),"-f","-",
               env["PGDATABASE"]]
        records = []
        for i,name in enumerate(matrix(reverse)):
            target = server if name=="Same" else client
            require(os.sched_getaffinity(postmaster)=={server},"postmaster CPU")
            data = block(masks(name,server,client,x,y),lambda:p.pinned(cmd,target,env,p.SQL))
            p.parse(data["report"])
            records.append(dict(name=name,client=target,**data))
            if (i+1)%6==0:
                print("Server",server,"row",(i+1)//6,"of 6",flush=True)
        return dict(server=server,rows=records)

    # The imported module is private to this process.
    p.series = series
    observations = p.local(binpath,cpus[:2])
    require(programs==dict(native=digest(server_bin),pgbench=digest(client_bin)),"program changes")
    idle = options[0][5:] if options else "default"
    return dict(kernel=platform.release(),idle=idle,source=digest(Path(__file__)),reader=READER,
                cpus=cpus,programs=programs,observations=observations)


def check(data,p):
    require(data["source"]==digest(Path(__file__)) and data["reader"]==READER,"source")
    cpus = data["cpus"]
    require(len(cpus)==len(set(cpus))==4 and all(type(i) is int and i>=0 for i in cpus),"CPUs")
    require(len(data["observations"])==2 and p.N==10000,"server restarts")
    rows = []
    for i,rec in enumerate(data["observations"]):
        s,c = cpus[i],cpus[1-i]
        require(s==rec["server"] and len(rec["rows"])==36,"server or count")
        for j,(r,name) in enumerate(zip(rec["rows"],matrix(i),strict=True)):
            require(r["name"]==name and r["client"]==(s if name=="Same" else c),"arrangement")
            jobs = r["loops"]
            expected = masks(name,s,c,*cpus[2:])
            require([v["cpu"] for v in jobs]==expected,"loop CPUs")
            elapsed,span = r["wall_ns"],r["window_ns"]
            us = p.parse(r["report"])
            require(type(span) is int and type(elapsed) is int and
                    0<us*1000*p.N<elapsed<span,"clock order")
            low,high,cpu = 0,0,0
            for v in jobs:
                require(v["observed"]==[[v["cpu"],5]]*2,"observed mask and policy")
                t = v["cpu_us"]
                require(v["exit"]==-15 and type(t) is int and 0<t*1000<=span+2000,"loop exit or time")
                low += max(0,t*1000-2000-(span-elapsed))
                high += min(elapsed,t*1000+2000)
                cpu += t
            require(0<=low<=high<=2*elapsed,"CPU bounds")
            rows.append(dict(direction=i,index=j+1,arrangement=name,tps_us=us,
                             startup_us=elapsed/(1000*p.N),jobs=len(jobs),cpu_us=cpu/p.N,
                             min_us=low/(1000*p.N),max_us=high/(1000*p.N)))
    require(sum(r["jobs"] for r in rows)==96,"loop count")
    return rows


def summary(rows,key):
    from statistics import fmean
    values = {}
    for name in LABELS:
        selected = [r[key] for r in rows if r["arrangement"]==name]
        require(len(selected)==len(rows)//6 and len(selected) in (6,12),"observations")
        values[name] = fmean(selected)
    a,b,c,d = [values[k] for k in LABELS[2:]]
    return dict(**values,client_gain=a-b,server_gain=a-c,both_gain=a-d,interaction=a+d-b-c)


def display(rows):
    for key in ("tps_us","startup_us","cpu_us"):
        data = summary(rows,key)
        print(key," ".join(f"{n} {data[n]:.3f}" for n in LABELS))
        if key=="tps_us":
            print("Spare minus Client %.3f, Spare minus Server %.3f, interaction %+.3f" %
                  (data["client_gain"],data["server_gain"],data["interaction"]))
    print("72 starts, 720,000 SELECTs. Times in microseconds per transaction.")


if __name__=="__main__":
    require(__debug__ and sys.flags.isolated and sys.version_info>=(3,10),"use Python 3.10+ and -I -B")
    os.umask(0o077)
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("bin",nargs="?",type=Path)
    cli.add_argument("cpus",nargs="*",type=int)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save",type=Path,help="new JSON file, runs on four CPUs")
    mode.add_argument("--check",type=Path,help="check a saved file without starting PostgreSQL")
    args = cli.parse_args()
    pg = reader()
    if args.check:
        require(not args.bin and not args.cpus,"use --check alone")
        display(check(json.loads(args.check.read_bytes()),pg))
    else:
        require(args.bin is not None and len(args.cpus)==4,"pass a bin directory and four CPU numbers")
        require(not args.save.exists() and not args.save.is_symlink() and args.save.parent.is_dir() and
                os.access(args.save.parent,os.W_OK),"choose a new path in a writable directory")
        data = launch(args.bin.resolve(),args.cpus,pg)
        rows = check(data,pg)
        with args.save.open("x",encoding="utf-8",newline="\n") as file:
            json.dump(data,file,indent=1)
            file.write("\n")
        display(rows)
