"""Write a self-contained HTML comparison. The input data stay local."""
from argparse import ArgumentParser
import csv
import json

import workload as w
from estimate import interval
from pathlib import Path

HERE = w.HERE
MODES = ("even","packed")
PLACEMENT = ("native","kpool","kfixed","kplus","stock","rule","table")
COST = ("gross","cost","control","adjusted","net","within","against_stock","against_pool")
CHECKS = (
    ("placement","cross4","even","native"),
    ("placement","split1","even","native"),
    ("pgbench","select1","both","gap"),
    ("placement","wide","difference","scatter_B"),
    ("placement","three","difference","scatter_B"),
    ("placement","wide","difference","scatter_A"),
    ("placement","wide","difference","change_B"),
)
FEE = json.loads((w.ENGINE/"confidence/tables/training-cost.json").read_bytes())["total_s"]


def keys():
    yield from CHECKS
    for m in MODES:
        for group in w.POLICIES:
            for field in PLACEMENT:
                yield "placement",group,m,field
        for field in COST:
            yield "rotation","elapsed",m,field


def pack(values):
    data = {}
    for key in keys():
        v = tuple(values[key])
        w.require(len(v)==9,"point, ends and six schedules")
        w.require(abs(sum(v[3:])/6-v[0])<2e-8,"estimate")
        data["/".join(key)] = [round(x,8) for x in v]
    return data


def measurements(vectors):
    data = {}
    for k in keys():
        v = vectors[k]
        data[k] = (*interval(v),*v)
    return pack(data)


def reference(root):
    data = {}
    for name in ("default","poll"):
        values = {}
        with (root/name/"estimates.csv").open(newline="",encoding="ascii") as f:
            for r in csv.DictReader(f):
                k = tuple(r[a] for a in ("test","group","mix","metric"))
                w.require(k not in values,"duplicate reference")
                values[k] = [float(r[col]) for col in ("value","value_lo","value_hi",
                                                       "r1","r2","r3","r4","r5","r6")]
        data[name] = pack(values)
        with (root/name/"processor.csv").open(newline="",encoding="ascii") as f:
            times = [r for r in csv.DictReader(f) if r["round"]!="check"]
        for phase,field in (("idle","qemu_cpus"),("placement","qemu_us"),("rotation","qemu_us")):
            seq = [r for r in times if r["phase"]==phase]
            w.require([r["round"] for r in seq]==list("123456"),"processor records")
            data[name]["qemu/"+phase] = round(sum(float(r[field]) for r in seq)/6,5)
    return (json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()


def render(raw,extra=None):
    data = json.loads(raw)
    w.require(list(data)==["default","poll"],"reference settings")
    if extra:
        kind,table = extra
        w.require(kind in ("direct","guest","container","unknown"),"machine label")
        data[kind] = table
    payload = json.dumps(dict(runs=data,training=FEE),allow_nan=False,separators=(",",":"))
    w.require("<" not in payload,"invalid report data")
    src = (HERE/"compare.template.html").read_bytes()
    w.require(src.count(b"@OBSERVATIONS@")==1,"template")
    return src.replace(b"@OBSERVATIONS@",payload.encode())


def write_local(path,kind,vectors):
    data = render((HERE/"reference.json").read_bytes(),(kind,measurements(vectors)))
    with path.open("xb") as f:
        f.write(data)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    opt = cli.parse_args()
    base = reference(HERE/"tables")
    for name,data in (("reference.json",base),("compare.html",render(base))):
        if opt.out:
            with (opt.out/name).open("xb") as f:
                f.write(data)
        else:
            w.require((HERE/name).read_bytes()==data,name)
    print("Matched the tables, reference and comparison.")
