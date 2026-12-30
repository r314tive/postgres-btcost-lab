"""Recheck the transfer and the three placement comparisons. No database or downloads."""
from argparse import ArgumentParser
from pathlib import Path
import re
from statistics import fmean
from tempfile import TemporaryDirectory
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import host_report
import readback
from compare_page import write_local
from rebuild import save
from workload import digest,require,ROUNDS

FULL = ("source","ready","generic")
SHORT = ("offline","fetch","builder","stop","stop_generic","stop_app")
MANUAL = [0,1,3,4,6,7]


def comparisons(label,v):
    def get(group,mix,metric):
        return v["placement",group,mix,metric]
    def delta(a,b):
        return tuple(x-y for x,y in zip(a,b,strict=True))
    def check_difference(values,claimed,message):
        require(all(abs(a-b)<1e-8 for a,b in zip(values,claimed,strict=True)),message)
    def row(name,t):
        require(len(t)==6,"six schedules")
        return dict(run=label,measure=name,mean_us=fmean(t),positive=sum(x>0 for x in t),
                    **{f"r{i}":x for i,x in enumerate(t,1)})
    yield row("placement",delta(get("wide","packed","native"),get("together","packed","native")))
    yield row("choice",get("together","packed","stock"))
    yield row("disagreement",delta(get("wide","difference","scatter_B"),
                                   get("together","difference","scatter_B")))
    for group in ("wide","together"):
        for mix in ("even","packed"):
            x,y,z = (get(group,mix,k) for k in ("native","kfixed","stock"))
            check_difference(delta(x,y),z,"live saving")
            check_difference(delta(get(group,mix,"kpool"),y),get(group,mix,"rule"),"allocator control")
            for key in ("native","kpool","kfixed","stock","rule","within","control"):
                yield row("_".join((group,mix,key)),get(group,mix,key))
        for a in "AB":
            yield row(group+"_scatter_"+a,get(group,"difference","scatter_"+a))
    for mix in ("even","packed"):
        values = {k:v["rotation","elapsed",mix,k] for k in ("gross","cost","net","control","within")}
        check_difference(delta(values["gross"],values["cost"]),values["net"],"replay cost")
        for k,vector in values.items():
            yield row("diagnostic_"+mix+"_"+k,vector)


def reference_files(hashes):
    require(set(hashes)=={"estimates.csv","orders.csv","histories.csv","percent.csv",
                          "training.csv","stages.csv","paths.csv","decisions.csv","local.html"},
            "nine reports")
    require(all(re.fullmatch(r"[a-f0-9]{64}",v) for v in hashes.values()),"report checksums")
    for f in ("paths.csv","decisions.csv"):
        require(hashes[f]==digest((HERE.parent/"tables/default"/f).read_bytes()),"plans and decisions")


def uniqueness(root):
    seen = set()
    for label in FULL+SHORT:
        for key in ROUNDS if label in FULL else ("check",):
            record = json.loads((root/label/key/"files.json").read_bytes())
            for prefix in ("t","y"):
                code = record[prefix+key+".tar.gz"]
                require(code not in seen,"duplicate sample")
                seen.add(code)
    require(len(seen)==54,"two drivers per sample")


def verify(label,folder,reference):
    samples = readback.series(folder)
    first = samples[0]
    require(first.bins==reference["programs"],"different programs")
    with TemporaryDirectory() as work:
        tables = Path(work)/"tables"
        vectors = host_report.outputs(samples,tables)
        write_local(tables/"local.html",first.host["kind"],vectors)
        expected = reference["reports"][label]
        require(len(expected)==9 and expected=={p.name:digest(p.read_bytes()) for p in tables.iterdir()},
                "guest reports differ")
    print(label,"matched eight tables and local.html")
    rows = list(comparisons(label,vectors))
    for r in rows[:3]:
        print(r["measure"],f'{r["mean_us"]:+.3f}',r["positive"],"positive schedules")
    return first,rows


def timings(elapsed):
    names = {"test_s","full_s","all_s","builder_s","pack_s","offline_s","fetch_s","pilot_s",
             "generic_pilot_s","generic_control_s","generic_pause_s","generic_all_s",
             "generic_test_s","generic_full_s","generic_save_s","generic_verify_s"}
    require(set(elapsed)==names and all(type(v) is int and v>0 for v in elapsed.values()),
            "elapsed seconds")
    # Rounded section clocks omit application startup, extraction and cleanup.
    parts = sum(elapsed["generic_"+k+"_s"] for k in ("test","full","save"))
    require(elapsed["generic_all_s"]>=parts-2,"application time")


def compare(root):
    saved = json.loads((root/"transfer.json").read_bytes())
    require(saved["kit"]==digest((HERE.parent/"btcost-linux.tar.gz").read_bytes()),"source kit")
    timings(saved["elapsed_s"])
    require(set(saved["reports"])==set(FULL),"complete reports")
    for hashes in saved["reports"].values():
        reference_files(hashes)
    uniqueness(root)
    hosts,rows = {},[]
    for label in FULL+SHORT:
        if label in FULL:
            check,data = verify(label,root/label,saved)
            rows.extend(data)
        else:
            require({d.name for d in (root/label).iterdir()}=={"check"},"controls only")
            check = readback.read(root/label/"check")
        host = hosts[label] = check.host
        require(host["kind"]=="guest" and host["hypervisor"] and host["idle"]=="default",label)
        manual = label not in ("fetch","stop","stop_generic","stop_app")
        require(host["cpus"]==(MANUAL if manual else list(range(6))),"CPU mask")
        release = "ubuntu" if label in ("generic","stop_generic","stop_app") else "alpine"
        require(host["kernel"]==saved["kernels"][release],"kernel")
        same = {k for k in check.bins if check.bins[k]==saved["programs"][k]}
        require(same==({"workbench"} if label=="fetch" else set(saved["programs"])),"program hashes")
    require(hosts["source"]==hosts["ready"]==hosts["offline"]==hosts["builder"],"inventory")
    require(hosts["fetch"]==hosts["stop"],"automatic CPUs")
    require(hosts["stop_generic"]==hosts["stop_app"],"Ubuntu controls")
    require(hosts["generic"]==hosts["stop_app"]|{"cpus":MANUAL,"topology":hosts["generic"]["topology"]},
            "same Ubuntu boot settings apart from the CPU list")
    require(len(set(saved["kernels"].values()))==2,"two kernels")
    return rows


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=HERE)
    cli.add_argument("--out",type=Path,help="write a new CSV instead of checking the saved one")
    args = cli.parse_args()
    require(__debug__,"run without -O")
    rows = compare(args.root)
    if args.out:
        save(args.out,rows)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"placement.csv"
            save(fresh,rows)
            require(fresh.read_bytes()==(args.root/"placement.csv").read_bytes(),"placement table")
    print("Three full runs used the same ten files.")
