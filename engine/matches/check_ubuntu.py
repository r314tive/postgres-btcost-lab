"""Rebuild three sets of estimates from the Ubuntu guest, without a server."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json

import analyze_column
import check_matches
import check_limit
import check_heap
import extras
import refresh
from probe import HERE, digest, readback, require

ROOT = HERE/"ubuntu"
PORTABLE = HERE.parent/"hosts/portable"
RUNS = {
    "pilot": ("j",check_limit,16,0),
    "entries": ("v",check_matches,8,48),
    "cutoffs": ("j",check_limit,16,128),
    "layouts": ("g",check_heap,16,64),
}


def read(path):
    return json.loads(path.read_bytes())


def inputs():
    return {f.name:digest(f.read_bytes()) for f in extras.FILES}


def files(root):
    return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob("*")
            if p.is_file()}


def elapsed(rows,code,controls,count,seconds):
    stages = [code+"check",*(code+str(i) for i in range(1,7))]
    require([r["stage"] for r in rows]==stages,"controls then six schedules")
    sizes = [controls]+6*[count]
    for r,n in zip(rows,sizes,strict=True):
        require((int(r["clusters"]),int(r["blocks"]),int(r["calls"]))==(n,n*256,n*245760),
                "schedule sizes")
    require(0<sum(float(r["driver_s"]) for r in rows)<seconds+1,"duration of all stages")
    return sum(int(r["calls"]) for r in rows[1:])


def run(root,name,seen):
    code,reader,controls,count = RUNS[name]
    folder = root/name
    receipt = read(folder/"receipt.json")
    source = read(PORTABLE/"transfer.json")
    require(receipt["application"]==source["ubuntu_app"] and receipt["inputs"]==inputs()
            and receipt["kit"]==extras.EXPECTED,
            "transfer inputs")
    require(receipt["cpus"]==list(range(12)) and 3*2**20<receipt["mem_kib"]<4*2**20,"machine")
    times = receipt["seconds"]
    require(set(times)=={"control_s","study_s","recheck_s"} and
            all(type(t) is int and t>=0 for t in times.values()) and
            times["control_s"]>0 and times["study_s"]>0,"elapsed seconds")
    expected = {"receipt.json","check","samples"}|({"tables"} if count else set())
    require({p.name for p in folder.iterdir()}==expected,"transfer contents")
    records = {k:v for k,v in files(folder).items() if k.startswith(("check/","samples/"))}
    require(records==receipt["records"],"records on return")
    base = readback.read(folder/"check")
    require(base.bins==source["programs"] and base.host==read(PORTABLE/"short/check/machine.json"),
            "controls on the Ubuntu guest")
    require(sum(s["calls"] for s in base.cost)==2949120,"initial controls")
    samples = folder/"samples"
    ids = [records["check/files.json"]]
    for path in samples.iterdir():
        require(read(path/"binaries.json")==base.bins and read(path/"machine.json")==base.host,
                "same build and CPUs")
        ids.append(records["samples/"+path.name+"/files.json"])
    require(len(ids)==len(set(ids)) and not seen.intersection(ids),"repeated sample")
    seen.update(ids)
    with TemporaryDirectory() as work:
        target = Path(work)/"tables"
        if count==0:
            require({p.name for p in samples.iterdir()}=={"jcheck"},"one control")
            _,_,cost,_,_ = analyze_column.read(samples/"jcheck")
            require(cost["clusters"]==controls and cost["calls"]==controls*245760,"pilot")
            try:
                reader.analyze(target,samples)
            except ValueError as exc:
                require("controls and six schedules required" in str(exc) and not target.exists(),
                        "partial run")
            else:
                raise ValueError("accepted controls as a complete run")
            require(receipt["ubuntu_tables"]=={},"tables for incomplete run")
            print("Checked the pilot and refused it as a complete run.")
            return 0
        reader.analyze(target,samples)
        require(files(target)==files(folder/"tables")==receipt["ubuntu_tables"],"table hashes")
        with (target/"stages.csv").open(newline="",encoding="ascii") as f:
            calls = elapsed(list(csv.DictReader(f)),code,controls,count,times["study_s"])
        print(name,calls,"measured calls,",len(receipt["ubuntu_tables"]),"tables matched")
        return calls


def main():
    require(__debug__,"run without -O")
    extras.build()
    seen = set()
    calls = sum(run(ROOT,name,seen) for name in RUNS)
    require(calls==353894400 and len(seen)==26,"total calls and distinct samples")
    require(refresh.page(ROOT/"cutoffs/tables")==(ROOT/"refresh.html").read_bytes(),
            "refresh charge page")
    print("Matched the Ubuntu results and the ANALYZE comparison.")


if __name__=="__main__":
    main()
