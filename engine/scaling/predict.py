"""Use single-reader costs in w1 to w3 to predict the effect of packing."""
from collections import defaultdict
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean
import csv
import io
import json
import re
import tarfile

HERE = Path(__file__).resolve().parent
WIDTHS = (1,2,3,4,6,8,12)
BUILDS = ("kpool","kfixed")


def single():
    raw = defaultdict(list)
    for i in range(1,4):
        with tarfile.open(HERE/"runs"/f"{i:02d}.tar.gz","r:gz") as src:
            for item in src:
                if not re.fullmatch(fr"results/w{i}/[0-9]{{4}}\.json",item.name):
                    continue
                r = json.load(src.extractfile(item))
                if r["build"] not in BUILDS:
                    continue
                g, = [g for g in r["catalog"]["steps"]["scale"]["groups"] if g["n"]==1]
                for mode,arm,_,_,_,ns,_,w in g["blocks"]:
                    if mode in (2,3) and arm==1:
                        assert w[0]==(960 if mode==3 else 0)
                        raw[r["case"],r["build"],10-mode].append(ns)
    assert len(raw)==48 and {len(v) for v in raw.values()}=={24}
    return {k:sum(v)/(24*960000) for k,v in raw.items()}


def finish(n,t7,t8):
    """Elapsed per completed call if the readers do not affect one another."""
    even = (.25*t7+.75*t8)/n
    most = min(1,n/4)
    least = max(0,1-3*n/4)
    packed = max(f*t7+(1-f)*t8 for f in (most,least))/n
    return even,packed


def predictions(cost):
    cases = sorted({c for c,_,_ in cost})
    assert len(cases)==12
    for n in WIDTHS:
        rows = []
        for c in cases:
            (e0,p0),(e1,p1) = [finish(n,cost[c,b,7],cost[c,b,8]) for b in BUILDS]
            even,packed = e0-e1,p0-p1
            rows.append(dict(even=even,packed=packed,d=packed-even))
            yield dict(readers=n,case=c,**rows[-1])
        yield dict(readers=n,case="mean",**{k:mean(r[k] for r in rows) for k in rows[0]})


def csv_bytes(rows):
    out = io.StringIO()
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow(rows[0].keys())
    for row in rows:
        writer.writerow(f"{v:.9f}" if isinstance(v,float) else v for v in row.values())
    return out.getvalue().encode()


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("run without -O")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    cost = single()
    rows = list(predictions(cost))
    rates = [dict(case=c,build=b,key7=cost[c,b,7],key8=cost[c,b,8])
             for c in sorted({c for c,_,_ in cost}) for b in BUILDS]
    for name,table in (("costs.csv",rates),("prediction.csv",rows)):
        if args.out:
            with (args.out/name).open("xb") as f:
                f.write(csv_bytes(table))
        elif (HERE/name).read_bytes()!=csv_bytes(table):
            raise SystemExit("different "+name)
    print("Readers    Even    Packed    Change")
    for r in rows:
        if r["case"]=="mean":
            print(f"{r['readers']:>7} {r['even']:+7.3f} {r['packed']:+9.3f} {r['d']:+9.3f}")
