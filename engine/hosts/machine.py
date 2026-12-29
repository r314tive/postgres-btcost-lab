"""Small, path-free Linux inventory. Absence of VM hints is inconclusive."""
from pathlib import Path
import os
import platform
import re
import shutil
import subprocess as sp

from workload import require

SYS = Path("/sys/devices/system/cpu")
KINDS = ("unknown","guest","container","direct")


def read(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return ""


def cpulist(spec):
    result = []
    for group in spec.split(","):
        require(re.fullmatch(r"[0-9]{1,5}(-[0-9]{1,5})?",group),"CPU list")
        lo,_,hi = group.partition("-")
        require(int(hi or lo)>=int(lo),"reversed interval")
        result.extend(range(int(lo),int(hi or lo)+1))
    require(len(set(result))==len(result),"duplicate CPU")
    return sorted(result)


def topology(cpu):
    d = SYS/f"cpu{cpu}"
    def number(field):
        x = read(d/"topology"/field)
        return int(x) if x.isdigit() else None
    ids = read(d/"topology"/"thread_siblings_list")
    return dict(cpu=cpu,package=number("physical_package_id"),core=number("core_id"),
                siblings=cpulist(ids) if ids else [],governor=read(d/"cpufreq/scaling_governor"))


def select(allowed,spec=None):
    if spec is not None:
        cpus = cpulist(spec)
    else:
        cpus = []
        for cpu in sorted(allowed):
            cores = topology(cpu)["siblings"]
            if cpu<1024 and not set(cores).intersection(cpus):
                cpus.append(cpu)
            if len(cpus)==6:
                break
    require(len(cpus)==6 and set(cpus)<=set(allowed) and max(cpus)<1024,
            "select six allowed CPUs numbered below 1024 with --cpus")
    return cpus


def detect(mode):
    exe = shutil.which("systemd-detect-virt")
    if exe:
        try:
            r = sp.run([exe,mode],capture_output=True,text=True,timeout=4)
            word = r.stdout.strip()
            if r.returncode in (0,1) and re.fullmatch(r"[a-z0-9_-]{1,40}",word):
                return word
        except (OSError,sp.TimeoutExpired):
            pass
    return "unavailable"


def hints(data):
    flags = []
    for key in ("vm","container"):
        if data[key] not in ("unavailable","none"):
            flags.append(key)
    flags.extend(k for k in ("hypervisor","wsl","virtual_dmi") if data[k])
    if data["clock"] in ("kvm-clock","hyperv_clocksource_tsc_page","xen"):
        flags.append("clock")
    return flags


def validate(data):
    cpus = data["cpus"]
    require(cpus==sorted(set(cpus)) and len(cpus)==6 and
            all(type(c) is int and 0<=c<1024 for c in cpus),"CPUs")
    require([t["cpu"] for t in data["topology"]]==cpus,"topology")
    for t in data["topology"]:
        require(not t["siblings"] or t["cpu"] in t["siblings"],"siblings")
    require(data["kind"] in KINDS,"operator label")
    require(data["kind"]!="direct" or not hints(data),"direct run conflicts with VM or container hints")
    require(data["idle"] in ("default","poll","halt","nomwait","other"),"idle setting")


def quotas():
    # cgroup v2, including visible ancestors. Don't store cgroup names.
    root = Path("/sys/fs/cgroup")
    lines = read("/proc/self/cgroup").splitlines()
    relative = next((s[3:] for s in lines if s.startswith("0::")),None)
    if relative is None or ".." in Path(relative).parts:
        return []
    p = root/relative.lstrip("/")
    values = []
    while p==root or root in p.parents:
        value = read(p/"cpu.max")
        if value:
            values.append(value)
        p = p.parent
    return values


def inventory(kind,cpus):
    info = read("/proc/cpuinfo").split("\n\n")[0]
    fields = {k.strip():v.strip() for k,sep,v in (line.partition(":") for line in info.splitlines()) if sep}
    dmi = " ".join(read(Path("/sys/class/dmi/id")/s) for s in ("sys_vendor","product_name"))
    idle = [s[5:] for s in read("/proc/cmdline").split() if s.startswith("idle=")]
    require(len(idle)<=1,"multiple idle settings")
    setting = idle[0] if idle else "default"
    kernel = platform.release()
    data = dict(kind=kind,cpus=cpus,topology=[topology(c) for c in cpus],
                cpu_model=fields.get("model name",""),arch=platform.machine(),
                kernel=kernel,python=platform.python_version(),vm=detect("--vm"),
                container=detect("--container"),wsl="microsoft" in kernel.lower(),
                hypervisor="hypervisor" in fields.get("flags","").split(),
                virtual_dmi=bool(re.search("qemu|kvm|vmware|virtual|xen|bochs|bhyve|amazon ec2",dmi,re.I)),
                clock=read("/sys/devices/system/clocksource/clocksource0/current_clocksource"),
                idle=setting if setting in ("default","poll","halt","nomwait") else "other",
                idle_driver=read(SYS/"cpuidle/current_driver"),
                schedstats=read("/proc/sys/kernel/sched_schedstats"),cpu_max=quotas())
    validate(data)
    return data


def prepare(kind,spec):
    require(platform.system()=="Linux" and os.geteuid()!=0,"run as an unprivileged user on Linux")
    allowed = os.sched_getaffinity(0)
    cpus = select(allowed,spec)
    require("se.nr_migrations" in read("/proc/self/sched") and
            len(read("/proc/self/schedstat").split())==3,"need Linux per-process scheduler counters")
    os.sched_setaffinity(0,cpus)
    require(sorted(os.sched_getaffinity(0))==cpus,"unexpected CPU mask")
    return inventory(kind,cpus)
