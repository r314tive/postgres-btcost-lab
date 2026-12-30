"""Read the controls from a 4 GiB Ubuntu guest. No server or network."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent.parent
sys.path[:0] = [str(d) for d in (LAB/"matches", LAB/"spare/ends", LAB/"hosts")]
import ends
import probe
import readback
from workload import digest, require


def read(path):
    return json.loads(path.read_bytes())


def check(root):
    receipt = read(root/"receipt.json")
    hashes = {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob("*")
              if p.is_file() and p!=root/"receipt.json"}
    require(len(hashes)==14 and hashes==receipt["samples"],"short sample digests")
    saved = read(HERE/"transfer.json")
    inputs = receipt["inputs"]
    require(inputs["btcost-ubuntu.pyz"]==saved["ubuntu_app"],"application")
    for name in ("matches/probe.py","spare/ends/ends.py","roundtrip/pgbench.py","hosts/btcost-linux.tar.gz"):
        require(inputs[Path(name).name]==digest((LAB/name).read_bytes()),name)
    require(receipt["cpus"]==list(range(12)) and 3*2**20<receipt["mem_kib"]<4*2**20,"machine")
    times = receipt["elapsed_s"]
    require(set(times)=={"control_s","check_s","repack_s","compare_s","extra_s"} and
            all(type(t) is int and t>0 for t in times.values()),"elapsed time")
    base = readback.read(root/"check")
    cpus = [0,2,4,6,8,10]
    require(base.bins==saved["programs"] and base.host["kernel"]==saved["kernels"]["ubuntu"]
            and base.host["kind"]=="guest" and base.host["hypervisor"]
            and base.host["cpus"]==cpus and base.host["idle"]=="default","Ubuntu controls")
    require(sum(s["calls"] for s in base.cost)==2949120,"control calls")
    rows,cost,host,bins = probe.read(root/"vcheck")
    require(host==base.host and bins==base.bins,"reuse")
    require(cost["clusters"]==8 and cost["calls"]==1966080,"additional controls")
    require(all(r["predicted"] for r in probe.prices(rows,"vcheck")),"second index")
    p = ends.reader()
    first = read(root/"select1.json")
    require([r["server"] for r in first]==[0,1],"short test CPUs")
    p.display(first)
    other = read(root/"ends.json")
    require(other["cpus"]==cpus[:4] and other["kernel"]==host["kernel"] and
            other["idle"]==host["idle"] and
            other["programs"]=={k:bins[k] for k in ("native","pgbench")},"pgbench setup")
    ends.display(ends.check(other,p))
    print("Both sets of controls used the same build. No timed schedules.")
    return receipt


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--files",type=Path,help="also check a directory with both ZIPs and runs.html")
    args = cli.parse_args()
    require(__debug__,"run without -O")
    info = check(HERE/"short")
    if args.files:
        for name in ("ready.zip","generic.zip","runs.html"):
            expected = info["comparison"] if name=="runs.html" else info["inputs"][name]
            require(expected==digest((args.files/name).read_bytes()),name)
        print("Matched the two ZIPs and comparison page.")
