"""Follow the four pairs in order. Use only checked receipts, at four readers."""
from collections import defaultdict
from itertools import product
import json

import study
import verify
from estimate import mean
from evidence import require

BUILDS = ("kpool","kfixed")
PAIRS = (("1",(0,)),("2",(1,)),("3",(2,)),("4",(3,)),
         ("later",(1,2,3)),("all",(0,1,2,3)))


def scan(root,stage,policies):
    """For each mix keep the start of the pair and the readings on B."""
    label = "place" if stage[0]=="t" else "scale"
    groups = defaultdict(dict)
    for path in sorted((root/"results"/stage).glob("[0-9][0-9][0-9][0-9].json")):
        r = json.loads(path.read_bytes())
        if r["build"] not in BUILDS:
            continue
        for g in r["catalog"]["steps"][label]["groups"]:
            if g["n"]!=4:
                continue
            policy = "wide" if stage[0]=="w" else policies[g["code"]]
            cell = groups[policy]
            start = {}
            for m,a,pair,hot,first,wall,monitor,*workers in g["blocks"]:
                if m>1:
                    continue
                def same(j):
                    return mean(w[j]==w[j+1] for w in workers) if label=="place" else None
                arm,before = start.setdefault((m,pair),("AB"[a],same(12)))
                if a==0:
                    continue
                row = verify.measure(wall,monitor,workers,4*g["calls"],first)
                if monitor:
                    row.update(cpu=row["client"]+row["backend"],
                               queue=row["client_wait"]+row["backend_wait"])
                row.update(first=arm,at_start=before,before_b=same(12),after_b=same(14))
                key = r["case"],r["rep"],pair,r["build"],m
                require(key not in cell,key)
                cell[key] = row
    return groups


def summarize(cell,indices,first):
    """Average each selected pair within a history, then the histories."""
    selected = {}
    for c in study.CASES:
        pairs = []
        for i in indices:
            arms = {cell[c,r,i,b,m]["first"] for r,b,m in product((0,1),BUILDS,(0,1))}
            require(len(arms)==1,"unmatched block order")
            if first=="both" or first in arms:
                pairs.append(i)
        if pairs:
            selected[c] = pairs
    require(len(selected)==(6 if first!="both" and len(indices)==1 else 12),first)

    def gain(c,r,i,m,col):
        return cell[c,r,i,"kpool",m][col]-cell[c,r,i,"kfixed",m][col]

    def d(c,r,i,col="elapsed"):
        return gain(c,r,i,1,col)-gain(c,r,i,0,col)

    def average(fn):
        return mean(mean(fn(c,i) for i in pairs) for c,pairs in selected.items())

    def saving(m):
        return average(lambda c,i:mean(gain(c,r,i,m,"elapsed") for r in (0,1)))

    def contribution(col):
        return average(lambda c,i:mean(d(c,r,i,col) for r in (0,1)))

    def pooled(col):
        if next(iter(cell.values())).get(col) is not None:
            return average(lambda c,i:mean(cell[c,r,i,b,m][col]
                                           for r,b,m in product((0,1),BUILDS,(0,1))))

    def difference(c,i):
        return d(c,0,i)-d(c,1,i)

    even,packed = saving(0),saving(1)
    return dict(histories=len(selected),even=even,packed=packed,d=packed-even,
                d_work=contribution("work"),d_gap=contribution("gap"),
                abs_mean=mean(abs(mean(difference(c,i) for i in pairs))
                              for c,pairs in selected.items()),
                abs_single=average(lambda c,i:abs(difference(c,i))),
                **{k:pooled(k) for k in ("elapsed","gap","cpu","queue",
                                          "at_start","before_b","after_b")})


def rows(root,stages,policies=study.SCHEDULING):
    for stage in stages:
        if stage.endswith("check") or stage.startswith("s"):
            continue
        for policy,cell in sorted(scan(root,stage,policies).items()):
            require(len(cell)==12*2*4*2*2,"missing blocks")
            for (pair,indices),arm in product(PAIRS,("both","A","B")):
                yield dict(stage=stage,policy=policy,pair=pair,first=arm,
                           **summarize(cell,indices,arm))
