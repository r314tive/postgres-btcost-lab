"""Move two low-priority loops around a local Workbench cluster."""
from pathlib import Path
import os
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"hosts"))
import workload as w
import machine
from workload import require, digest, records
from followup import Followup
from run import write_json

ORIGINAL = {
    "jcheck":("tcheck",0),
    "j1":("t1",0), "j2":("t1",2), "j3":("t1",3), "j4":("t1",1),
    "j5":("t4",1), "j6":("t4",3), "j7":("t4",2), "j8":("t4",0),
}
BUILDS = ("native","kpool","kfixed")
STAGES = {k:(*w.STAGES[old][:2],list(BUILDS)) for k,(old,_) in ORIGINAL.items()}
POSITIONS = ("off","spare","AB","CD")
MASKS = ((),(4,5),(0,1),(2,3))
SQUARE = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
POLICIES = w.POLICIES
PINNED = ("together","across","half","one","apart")
readers,allowed,order = w.readers,w.allowed,w.order


def epoch(stage):
    return w.epoch(ORIGINAL[stage][0])


def cases(stage):
    return w.cases(ORIGINAL[stage][0])


def program():
    source = w.program()
    jobs = (HERE/"jobs.c").read_bytes()
    edits = (
        (b"static void print_session(",jobs+b"\nstatic void print_session("),
        (b'    printf("]}");\n}\n\nstatic void group(',
         b'    print_jobs();\n    printf("]}");\n}\n\nstatic void group('),
        (b"    memset(schedule,0,", b"    memset(bg,0,sizeof(bg));\n    memset(schedule,0,"),
        (b"        snapshot(b,0);", b"""        Background *g=&bg[b->pair];
        if (j%4==0) launch_jobs(g,b->pair);
        snapshot(b,0);
        sample_jobs(g,j%4,0);"""),
        (b"        snapshot(b,1);", b"""        sample_jobs(g,j%4,1);
        snapshot(b,1);
        if (j%4==3) stop_jobs(g);"""),
        (b"argc!=12",b"argc!=13"),
        (b"    choose_cpus();",b"""    if (!getuid() || argv[12][0]<'0' || argv[12][0]>'3' || argv[12][1])
        fail("unprivileged guest and order number required");
    rotation=argv[12][0]-'0';
    choose_cpus();"""),
        (b"i<argc;++i",b"i<argc-1;++i"),
    )
    for before,after in edits:
        require(source.count(before)==1,before)
        source = source.replace(before,after)
    return source


SOURCE = digest(w.WIRE+program())


def inputs(stage):
    parent,r = ORIGINAL[stage]
    raw = w.frozen()[parent]
    result = {}
    e = epoch(stage)
    for rank,case in enumerate(cases(stage)):
        name = case+"-pinned-live.sql"
        prefix = b'"$HOME/lab/conf/place" '+" ".join(map(str,(1,e,rank,*order(e,rank)))).encode()
        require(raw[name].count(prefix+b"`")==1,name)
        result[name] = raw[name].replace(prefix,prefix+b" "+str(r).encode())
    return {stage:result}


def check_pair(rec,blocks,pos,cpus,pids):
    require(set(rec)=={"position","window_ns","brackets_ns","jobs"},"loop record")
    require(type(rec["position"]) is int and rec["position"]==pos,"wrong position")
    mask = [cpus[i] for i in MASKS[pos]]
    require([j["cpu"] for j in rec["jobs"]]==mask,"wrong loop CPUs")
    window = rec["window_ns"]
    require(type(window) is int and sum(b[5] for b in blocks)<window<240*10**9,"loop window")
    limits = rec["brackets_ns"]
    require(len(limits)==len(blocks)==4 and all(type(t) is int for t in limits),"loop count")
    if pos==0:
        require(limits==[0]*4,"off position")
        return
    require(all(t>=b[5] for t,b in zip(limits,blocks)) and sum(limits)<window,"clock brackets")
    for j in rec["jobs"]:
        require(set(j)=={"pid","policy","cpu","cpu_ns","total_us"},"loop fields")
        w.width.add_pid(pids,j["pid"])
        require(type(j["cpu"]) is int and type(j["policy"]) is int and j["policy"]==5,"SCHED_IDLE")
        values,total = j["cpu_ns"],j["total_us"]
        require(type(total) is int and 0<total*1000<=window+2000,"loop CPU time")
        require(len(values)==4 and all(type(v) is int and 0<=v<=b+2000
                for v,b in zip(values,limits)),"loop samples")
        require(sum(values)<=total*1000+2000,"loop CPU budget")


def client(data,stage,job):
    original = list(w.check_place.client(data,stage,job,fixture=sys.modules[__name__],source=SOURCE))
    require(data["cpus"]==list(range(6)),"six guest CPUs")
    rank = data["rank"]
    index = (rank+ORIGINAL[stage][1])%4
    shift = (rank+epoch(stage))%6
    rotated = data["cpus"][shift:]+data["cpus"][:shift]
    for g in data["groups"]:
        policy = POLICIES[g["code"]]
        pids = {r["pid"] for r in g["workers"]}
        pids.update(s["pid"] for r in g["workers"] for s in r["sessions"])
        expect = SQUARE[index] if policy in PINNED else (0,0,0,0)
        require(len(g["background"])==4,"missing position")
        for i,(meta,pos) in enumerate(zip(g["background"],expect)):
            blocks = g["blocks"][4*i:4*i+4]
            require(all(b[2]==i for b in blocks),"pair number")
            check_pair(meta,blocks,pos,rotated,pids)
    yield from original


def suite():
    return Followup(sys.modules[__name__],"place",client,None,32,70778880)


def collect(base,root,stage):
    host = machine.prepare("guest",None)
    require(host["hypervisor"] and host["virtual_dmi"] and host["cpus"]==list(range(6))
            and host["idle"]=="default","use an idle six-CPU test guest")
    require((base/"rules-built").is_file() and (base/"lab/conf/wire.c").read_bytes()==w.WIRE,"build")
    root.mkdir(mode=0o700)
    for name in ("tmp","lab","lab/patches","lab/conf","sample"):
        (root/name).mkdir()
    for name in ("b8","pgworkbench","wb","lab/driver.py","lab/trial.py","lab/run_signal.py",
                 "lab/conf/wire.c",*("lab/patches/"+b+".patch" for b in (*BUILDS,"project"))):
        (root/name).symlink_to(base/name)
    sql = inputs(stage)
    w.study.earlier.old.write(sql[stage],root/"lab"/stage)
    (root/"lab/conf/place.c").write_bytes(program())
    pg = base/"b8/inst"
    sp.run(["cc","-O2","-Wall","-Wextra","-Werror","-std=c99","-I"+str(pg/"include"),
            '-DWIRE_SOURCE="'+SOURCE+'"',"lab/conf/place.c","-L"+str(pg/"lib"),
            "-Wl,-rpath,"+str(pg/"lib"),"-lpq","-o","lab/conf/place"],cwd=root,check=True)
    env = dict(PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",HOME=str(root),TMPDIR=str(root/"tmp"))
    seed,reps,builds = STAGES[stage]
    files = ("lab/conf/place","pgworkbench","b8/inst/lib/libpq.so",
             *("b8/variants/"+b+"/bin/postgres" for b in BUILDS))
    def hashes():
        return {f:digest((root/f).read_bytes()) for f in files}
    binaries = hashes()
    print("BEGIN",stage,flush=True)
    start = time.monotonic_ns()
    sp.run([sys.executable,"-B","lab/driver.py",stage,str(seed),str(reps),"15633",*builds],
           env=env,cwd=root,check=True)
    elapsed = time.monotonic_ns()-start
    print("END",stage,flush=True)
    suite().checked(root/"lab",sql)
    require(host==machine.inventory("guest",host["cpus"]) and hashes()==binaries,"machine or binaries")
    out = root/"sample"
    records.pack(root/"lab",out/"runs.tar.gz",sql,STAGES)
    write_json(out/"machine.json",host)
    write_json(out/"binaries.json",binaries)
    write_json(out/"time.json",dict(stage=stage,elapsed_ns=elapsed))
    write_json(out/"files.json",{f.name:digest(f.read_bytes()) for f in out.iterdir()})


if __name__=="__main__":
    require(__debug__ and len(sys.argv)==2 and sys.argv[1] in STAGES,"choose one guest stage")
    os.umask(0o077)
    home = Path.home()
    collect(home/"r",home/"busy",sys.argv[1])
