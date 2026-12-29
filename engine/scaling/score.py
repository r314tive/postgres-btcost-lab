"""Score the fixed prediction on the second half of the runs."""
from collections import defaultdict
from itertools import product
import csv

import study
from estimate import mean
from evidence import require

BUILDS = ("kpool","kfixed")
TEST = tuple(("width","wide",n) for n in study.COUNTS)+(("pin","paired",4),)


def frozen():
    with (study.HERE/"prediction.csv").open(newline="",encoding="utf-8") as file:
        rows = [r for r in csv.DictReader(file) if r["case"]!="mean"]
    pred = {(int(r["readers"]),r["case"]):float(r["d"]) for r in rows}
    require(len(pred)==len(rows) and set(pred)==set(product(study.COUNTS,study.CASES)),
            "incomplete prediction")
    return pred


def tables(rows):
    pred = frozen()
    index = defaultdict(dict)
    for r in rows:
        k = r["stage"]
        if k not in ("w4","w5","w6","p4","p5","p6"):
            continue
        group = ("width" if k[0]=="w" else "pin",r["policy"],r["n"])
        if group not in TEST or r["arm"]!="B" or r["build"] not in BUILDS:
            continue
        if r["mode"] not in study.MODES[:2]:
            continue
        key = (group,r["case"],r["build"],r["mode"])
        run = (k[1],r["rep"])
        require(run not in index[key],"duplicate run")
        index[key][run] = r["elapsed"]
    runs = tuple(product("456",range(2)))
    require(all(set(v)==set(runs) for v in index.values()),"missing order")
    scores,detail = [],[]
    for group in TEST:
        profile,policy,n = group
        cond = dict(profile=profile,policy=policy,readers=n)
        results = []
        for c in study.CASES:
            def saved(m):
                x,y = (index[group,c,b,m] for b in BUILDS)
                return mean(x[i]-y[i] for i in runs)
            even,packed = map(saved,study.MODES[:2])
            d = packed-even
            p = pred[n,c]
            row = dict(even=even,packed=packed,prediction=p,d=d,
                       error=abs(d-p),zero_error=abs(d))
            results.append(row)
            detail.append(dict(**cond,case=c,**row))
        scores.append(dict(**cond,**{k:mean(r[k] for r in results) for k in results[0]},
                           closer=sum(r["error"]<r["zero_error"] for r in results)))
    yield "accuracy",scores
    yield "observed",detail
