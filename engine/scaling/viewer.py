"""Build the offline reader comparison from the verified CSV tables."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import json

HERE = Path(__file__).resolve().parent


def read(folder,table):
    with (folder/(table+".csv")).open(encoding="utf-8",newline="") as file:
        yield from csv.DictReader(file)


def key(r):
    return r["profile"],r["policy"],int(r["readers"])


def numbers(row,columns):
    return [float(row[k]) for k in columns.split()]


def payload(folder):
    groups = {}
    for r in read(folder,"comparisons"):
        group = groups.setdefault(key(r),dict(profile=r["profile"],policy=r["policy"],
            n=int(r["readers"]),calls=int(r["calls"]),pairs={},cases={}))
        pair = group["pairs"].setdefault(r["base"]+"/"+r["build"],
                                         dict(fee=float(r["fee_s"])))
        pair[r["mode"]] = numbers(r,"base_us alternative_us saved saved_lo saved_hi pct")
    for r in read(folder,"interactions"):
        if r["arm"]!="B":
            continue
        pair = groups[key(r)]["pairs"][r["base"]+"/"+r["build"]]
        pair["change"] = numbers(r,"d d_lo d_hi e1 e2 e3 e4 e5 e6")
    for r in read(folder,"histories"):
        history = groups[key(r)]["cases"].setdefault(r["case"],{})
        history[r["build"]] = [r["key7_plan"],*numbers(r,"even packed")]
    if len(groups)!=18:
        raise ValueError("missing conditions")
    for g in groups.values():
        warm = g["profile"]=="width"
        if len(g["cases"])!=12 or len(g["pairs"])!=(10 if warm else 6):
            raise ValueError("builds and histories")
        for p in g["pairs"].values():
            if abs(p["packed"][2]-p["even"][2]-p["change"][0])>2e-7:
                raise ValueError("change in saving")
    return list(groups.values())


def page(folder):
    template = (HERE/"viewer.html.in").read_text(encoding="utf-8")
    data = json.dumps(payload(folder),allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    if template.count("@@READERS@@")!=1:
        raise ValueError("template")
    return template.replace("@@READERS@@",data).encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tables",type=Path,default=HERE/"tables")
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    body = page(args.tables)
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"readers.html").read_bytes():
        raise SystemExit("different page")
