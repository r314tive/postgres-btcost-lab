"""Add two barriers outside selected Workbench blocks in a disposable guest."""
from pathlib import Path
import os
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"hosts"))
import workload as w
import machine
import run
from workload import require, digest, records
from followup import Followup

STAGES = {s:(433617,1,["native","kfixed"]) for s in ("tcheck","t1")}
POLICIES = w.POLICIES
readers,allowed,epoch,cases,order = w.readers,w.allowed,w.epoch,w.cases,w.order
GROUPS = ("together","across","half","one","apart")


def program():
    code = w.program()
    c = (HERE/"markers.c").read_bytes()
    for before,after in ((b"static void group(",c+b"\nstatic void group("),
                         (b"        snapshot(b,0);",b"        boundary(b,0);\n        snapshot(b,0);"),
                         (b"        snapshot(b,1);",b"        snapshot(b,1);\n        boundary(b,1);")):
        require(code.count(before)==1,before)
        code = code.replace(before,after)
    return code


SOURCE = digest(w.WIRE+program())


def frozen(stage):
    require(stage in STAGES,stage)
    orig = w.frozen()[stage]
    selected = w.study.CHECK if stage=="tcheck" else ("long","drift")
    return {stage:{c+"-pinned-live.sql":orig[c+"-pinned-live.sql"] for c in selected}}


def client(data,stage,job):
    yield from w.check_place.client(data,stage,job,fixture=sys.modules[__name__],source=SOURCE)


def suite():
    return Followup(sys.modules[__name__],"place",client,None,32,4*32*3840)


def clock_events():
    devices = [machine.read(Path(f"/sys/devices/system/clockevents/clockevent{i}/current_device"))
               for i in range(6)]
    flags = [line.partition(":")[2].split() for line in machine.read("/proc/cpuinfo").splitlines()
             if line.startswith("flags")]
    require(len(flags)==6,"CPU flags")
    return dict(devices=devices,deadline=["tsc_deadline_timer" in cpu for cpu in flags])


def capture(base,root,stage):
    machine_info = machine.prepare("guest",None)
    require(machine_info["hypervisor"] and machine_info["cpus"]==list(range(6)),"isolated guest")
    require((base/"rules-built").is_file() and (base/"lab/conf/wire.c").read_bytes()==w.WIRE,"build")
    root.mkdir(mode=0o700)
    for f in ("tmp","lab","lab/patches","lab/conf","sample"):
        (root/f).mkdir()
    for f in ("b8","pgworkbench","wb","lab/driver.py","lab/trial.py","lab/run_signal.py",
              "lab/patches/native.patch","lab/patches/project.patch","lab/patches/kfixed.patch",
              "lab/conf/wire.c"):
        (root/f).symlink_to(base/f)
    sql = frozen(stage)
    w.study.earlier.old.write(sql[stage],root/"lab"/stage)
    code = program()
    (root/"lab/conf/place.c").write_bytes(code)
    pg = base/"b8/inst"
    sp.run(["cc","-O2","-Wall","-Wextra","-Werror","-std=c99","-I"+str(pg/"include"),
            '-DWIRE_SOURCE="'+SOURCE+'"',"lab/conf/place.c","-L"+str(pg/"lib"),
            "-Wl,-rpath,"+str(pg/"lib"),"-lpq","-o","lab/conf/place"],cwd=root,check=True)
    env = dict(PATH="/usr/local/bin:/usr/bin:/bin",LC_ALL="C",HOME=str(root),TMPDIR=str(root/"tmp"))
    seed,reps,builds = STAGES[stage]
    sp.run([sys.executable,"-B","lab/driver.py",stage,str(seed),str(reps),"15633",*builds],
           env=env,cwd=root,check=True)
    suite().checked(root/"lab",sql)
    out = root/"sample"
    records.pack(root/"lab",out/"runs.tar.gz",sql,STAGES)
    run.write_json(out/"machine.json",machine_info)
    run.write_json(out/"timers.json",clock_events())
    files = ("lab/conf/place","pgworkbench","b8/inst/lib/libpq.so",
             "b8/variants/native/bin/postgres","b8/variants/kfixed/bin/postgres")
    run.write_json(out/"binaries.json",{p:digest((root/p).read_bytes()) for p in files})


if __name__=="__main__":
    require(__debug__ and sys.argv[1:] in (["tcheck"],["t1"]),"choose tcheck or t1")
    os.umask(0o077)
    home = Path.home()
    capture(home/"r",home/"rec",sys.argv[1])
