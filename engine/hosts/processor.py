"""Read the Windows counters surrounding a whole Workbench schedule."""
from datetime import datetime
import json

from workload import require

ORDER = ("DP","PD","PD","DP","DP","PD")
COUNTERS = ("idle","kernel","user","qkernel","quser")


def span(a,b,logical):
    wall = (b["monotonic_ns"]-a["monotonic_ns"])/1e9
    ticks = {k:(b[k]-a[k])*1e-7 for k in COUNTERS}
    require(min(ticks.values())>=0 and wall>0,"decreasing clocks")
    total = ticks["kernel"]+ticks["user"]
    busy = total-ticks["idle"]
    qemu = ticks["qkernel"]+ticks["quser"]
    require(abs(total/logical-wall)<max(.1,.05*wall),"clock agreement")
    require(0<=busy<=total and 0<=qemu<=total,"processor time")
    return dict(wall_s=wall,qemu_s=qemu,qemu_cpus=qemu/wall,nonidle_cpus=busy/wall,
                other_cpus=(busy-qemu)/wall)


def phases(doc,sample):
    mode = {"default":"D","poll":"P"}[sample.host["idle"]]
    require(sample.host["kind"]=="guest" and sample.host["hypervisor"],"expected a Linux guest")
    require((doc["round"],doc["mode"])==(sample.name,mode),"boot label")
    logical = doc["logical_cpus"]
    require(logical==32,"processor count")
    names = [c["stage"] for c in sample.cost]+["pgbench"]
    expected = ["before","off","login","ready","idle"]
    expected += [f"{k} {n}" for n in names for k in ("BEGIN","END")]+["__LAB_DONE__"]
    seq = doc["samples"]
    require([r["phase"] for r in seq]==expected,"measurement boundaries")
    for x in seq:
        require(all(type(x[k]) is int and x[k]>=0 for k in ("monotonic_ns",*COUNTERS)),"ticks")
    for a,b in zip(seq,seq[1:]):
        require(a["monotonic_ns"]<b["monotonic_ns"] and
                datetime.fromisoformat(a["utc"])<datetime.fromisoformat(b["utc"]),"time order")
        require(all(a[k]<=b[k] for k in COUNTERS),"counter order")
    for name,i in (("off",0),("idle",3)):
        values = span(seq[i],seq[i+1],logical)
        require(values["wall_s"]>=(4.9 if name=="off" else 5.9),"short baseline")
        if name=="off":
            require(values["qemu_s"]==0,"QEMU already running")
        yield dict(round=sample.name,phase=name,start=seq[i]["utc"],**values,
                   calls=None,wall_us=None,qemu_us=None)
    for j,key in enumerate(names):
        a,b = seq[5+2*j:7+2*j]
        values = span(a,b,logical)
        calls = sample.cost[j]["calls"] if j<2 else 160000
        if j<2:
            elapsed = sample.cost[j]["driver_s"]
            require(abs(values["wall_s"]-elapsed)<max(1.0,.02*elapsed),"guest and host stage times")
        yield dict(round=sample.name,phase=("placement","rotation","pgbench")[j],
                   start=a["utc"],**values,calls=calls,wall_us=values["wall_s"]*1e6/calls,
                   qemu_us=values["qemu_s"]*1e6/calls)


def collect(folder,samples):
    require({p.name for p in folder.iterdir()}=={s.name+".json" for s in samples},"host records")
    docs = [json.loads((folder/(s.name+".json")).read_bytes()) for s in samples]
    return docs,[r for doc,s in zip(docs,samples) for r in phases(doc,s)]


def chronology(left,right):
    require(len(left)==len(right)==7,"boot count")
    ordered = []
    for i,letters in enumerate(("DP",*ORDER)):
        for mode in letters:
            doc = (left if mode=="D" else right)[i]
            require(doc["round"]==("check" if not i else str(i)) and doc["mode"]==mode,"order")
            ordered.append(doc["samples"])
    for a,b in zip(ordered,ordered[1:]):
        require(a[-1]["monotonic_ns"]<b[0]["monotonic_ns"] and
                datetime.fromisoformat(a[-1]["utc"])<datetime.fromisoformat(b[0]["utc"]),
                "boot sequence")


def metrics(rows):
    result = {}
    for phase in ("off","idle","placement","rotation","pgbench"):
        group = [r for r in rows if r["phase"]==phase and r["round"]!="check"]
        require([r["round"] for r in group]==list("123456"),"six schedules")
        for field in ("wall_s","qemu_s","qemu_cpus","nonidle_cpus","other_cpus","wall_us","qemu_us"):
            if group[0][field] is not None:
                result["windows",phase,"all",field] = tuple(r[field] for r in group)
    for field in ("wall_s","qemu_s"):
        a,b = (result["windows",name,"all",field] for name in ("placement","rotation"))
        result["windows","both","all",field] = tuple(x+y for x,y in zip(a,b))
    return result
