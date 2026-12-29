"""Time to finish a fixed number of calls. Resample whole pairs of orders."""
from collections import defaultdict
from itertools import product
from statistics import median
import json
import random

import prepare as p
from evidence import require
from phases import save

CASES = tuple(sorted(p.GRID))
CELLS = tuple(product(p.BUILDS,p.MODES))
PAIRS = (0,1,2)
DRAWS = 2500
SEED = 291219
# Four blocks per arm, four workers, N calls per worker. Twice the median
# below is integral even when there are two distinct middle observations.
SCALE = 2*4*4*p.N*1000
TARGET = ("kpool","kfixed")


def collect(blocks):
    total = defaultdict(int)
    seen = set()
    for r in blocks:
        i = 2*p.TIMED.index(r["stage"])+r["rep"]
        key = (r["case"],r["build"],r["mode"],r["arm"],i)
        identity = (*key,r["pair"])
        require(identity not in seen, "duplicate block")
        seen.add(identity)
        total[key] += r["wall_ns"]
    require(seen==set(product(CASES,p.BUILDS,p.MODES,(0,1),range(6),range(4))),
            "incomplete blocks")
    return total


def center(x):
    ordered = sorted(x)
    require(len(ordered)>0 and len(ordered)%2==0,"need paired observations")
    mid = len(ordered)//2
    return ordered[mid-1]+ordered[mid]


def values(data,c,draw):
    ids = [2*i+j for i in draw for j in (0,1)]
    return [center(data[c,b,m,1,i] for i in ids) for b,m in CELLS]


def totals(rows):
    return dict(zip(CELLS,map(sum,zip(*rows))))


def samples(data):
    rng = random.Random(SEED)
    cache = [[values(data,c,d) for d in product(PAIRS,repeat=3)] for c in CASES]
    for _ in range(DRAWS):
        yield totals([rng.choice(v) for v in cache])


def interval(series):
    a = sorted(series)
    return a[len(a)//40],a[39*len(a)//40]


def change(d,base,test,mode):
    return d[base,mode]-d[test,mode]


def difference(d,base,test):
    return change(d,base,test,"one")-change(d,base,test,"even")


def decision(estimate,lo,hi):
    if estimate>=1 and lo>0:
        return "one"
    if estimate<=-1 and hi<0:
        return "even"
    return "open"


def analyse(data,draws):
    group = {c:dict(zip(CELLS,values(data,c,PAIRS))) for c in CASES}
    full = totals([values(data,c,PAIRS) for c in CASES])
    scale = SCALE*len(CASES)
    rows,averages = [],[]
    for b,m in CELLS:
        control = []
        for c in CASES:
            a = [data[c,b,m,0,i] for i in range(6)]
            z = [data[c,b,m,1,i] for i in range(6)]
            delta = center(u-v for u,v in zip(a,z))
            control.append(delta)
            rows.append(dict(case=c,build=b,mode=m,off_us=center(a)/SCALE,
                             on_us=group[c][b,m]/SCALE,paired_us=delta/SCALE))
        averages.append(dict(build=b,mode=m,on_us=full[b,m]/scale,
                             paired_us=sum(control)/scale))
    fees = json.loads((p.inputs.OLD/"tables/training-cost.json").read_bytes())
    cost = dict(native=0,kpool=0,kfixed=0,kplus=fees["total_s"],
                klinear=fees["total_s"]+fees["linear_seconds"])
    effects,comparisons = [],[]
    for i,a in enumerate(p.BUILDS):
        for b in p.BUILDS[i+1:]:
            delta = difference(full,a,b)
            pct = 100*delta/full[a,"even"]
            by = [difference(x,a,b) for x in draws]
            lo,hi = interval(by)
            left,right = interval(100*d/t[a,"even"] for d,t in zip(by,draws))
            per_pair = [difference(totals([values(data,c,[j]) for c in CASES]),a,b)
                        for j in PAIRS]
            effects.append(dict(baseline=a,build=b,d_us=delta/scale,
                    low_us=lo/scale,high_us=hi/scale,pct=pct,low=left,high=right,
                    smallest_pair_us=min(per_pair)/scale,largest_pair_us=max(per_pair)/scale,
                    larger_one=sum(difference(group[c],a,b)>0 for c in CASES),
                    verdict=decision(pct,left,right)))
            for m in p.MODES:
                diff = change(full,a,b,m)
                loss,win = interval(100*change(x,a,b,m)/x[a,m] for x in draws)
                bycase = [100*change(group[c],a,b,m)/group[c][a,m] for c in CASES]
                fee = cost[b]-cost[a]
                comparisons.append(dict(baseline=a,build=b,mode=m,
                        base_us=full[a,m]/scale,test_us=full[b,m]/scale,
                        saved_us=diff/scale,saving_pct=100*diff/full[a,m],
                        low=loss,high=win,worst=CASES[bycase.index(min(bycase))],
                        worst_pct=min(bycase),losses5=sum(t<=-5 for t in bycase),
                        setup_s=fee,net_100M_s=100*diff/scale-fee))
    return rows,averages,effects,comparisons


def diagnostics(blocks):
    out = []
    for m in p.MODES:
        for b in p.BUILDS:
            rows = [r for r in blocks if r["build"]==b and r["mode"]==m and r["arm"]==1]
            require(len(rows)==288,(b,m))
            out.append(dict(mode=m,build=b,blocks=len(rows),
                       median_worker_us=median(r["worker_us"] for r in rows),
                       median_last_us=median(r["last_us"] for r in rows),
                       median_start_us=median(r["start_spread_us"] for r in rows),
                       median_signals_us=median(r["signals_us"] for r in rows),
                       median_overlap_pct=median(r["overlap_pct"] for r in rows),
                       no_overlap=sum(r["overlap_pct"]==0 for r in rows)))
    return out


def run(blocks,out):
    import reader_report
    data = collect(blocks)
    tables = analyse(data,list(samples(data)))
    for name,rows in zip(("cases","means","placement","comparisons"),tables):
        save(out,name+".csv",rows)
    diag = diagnostics(blocks)
    save(out,"diagnostics.csv",diag)
    (out.parent/"results.md").write_bytes(reader_report.render(*tables,diag).encode())
