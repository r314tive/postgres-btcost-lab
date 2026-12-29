"""Subtract the cost of the live decision from the saving with a recorded path."""
from itertools import product
from math import isclose

import fixture as f
import estimate as est
from fixture import study,require
from estimate import mean,subtract,columns

FIELDS = ("elapsed","backend","queue","gap")
VARIANTS = ("gross","cost","saving","duplicate")


def split(a,b,c,d):
    t = (b+d)/2
    values = dict(A=a,B=b,C=c,D=d,gross=a-c,cost=t-c,saving=a-t,duplicate=b-d)
    require(isclose(values["gross"]-values["cost"],values["saving"],abs_tol=1e-8),
            "cost decomposition")
    return values


def group(rows):
    index = {}
    for r in rows:
        key = (r["n"],r["mode"],r["build"],r["case"],f.epoch(r["stage"]),r["rep"],r["arm"])
        require(key not in index,key)
        index[key] = r
    axes = f.READERS,study.MODES,f.BUILDS,study.CASES,range(est.N),range(2)
    require(set(index)==set(product(*axes,f.ARMS)),"missing observation")
    result = {}
    for key in product(*axes):
        seq = [index[key+(arm,)] for arm in f.ARMS]
        paths = {r["paths"] for r in seq}
        require(len(paths)==1,"session plan changed")
        result[key] = dict(paths=seq[0]["paths"],
                           **{k:split(*(row[k] for row in seq)) for k in FIELDS})
    return result


def summarize(arms):
    row = {a:mean(arms[a]) for a in f.ARMS}
    for name in VARIANTS:
        row.update(columns(name,arms[name]))
    return row


def action(n,opened,chosen):
    require(0<=chosen<=opened<=n and n>0,"invalid path counts")
    if chosen==n:
        return "use V"
    if chosen:
        return "mixed"
    return "retry V" if opened else "stay on U"


def pure(observed,openings):
    """Descriptive split after q1. Use every call, including those with no retry."""
    for n,key in product(f.READERS,("7","8")):
        m = "only"+key
        groups = {}
        for r in openings:
            if r["readers"]!=n or r["mode"]!=m:
                continue
            counts = tuple(r[name+key] for name in ("live","open","choose"))
            groups.setdefault(action(*counts),[]).append((r["case"],counts))
        require(sorted(c for group in groups.values() for c,_ in group)==sorted(study.CASES),
                "history coverage")
        for label,group in sorted(groups.items()):
            cases = [case for case,_ in group]
            totals = [sum(col) for col in zip(*(counts for _,counts in group))]
            for k in ("elapsed","backend"):
                def values(b,name):
                    return tuple(mean(observed[n,m,b,c,e,r][k][name]
                                      for c,r in product(cases,(0,1))) for e in range(est.N))
                gross = values("kknown","gross")
                cost = values("kknown","cost")
                placebo = values("kfixed","cost")
                yield dict(readers=n,key=key,action=label,histories=len(cases),cases=" ".join(cases),
                           calls=totals[0],opens=totals[1],chosen=totals[2],metric=k,
                           **columns("gross",gross),**columns("cost",cost),
                           **columns("net",subtract(gross,cost)),control=mean(placebo),
                           **columns("adjusted",subtract(cost,placebo)),
                           **columns("original_net",values("kfixed","saving")))


def tables(rows,openings=None):
    observed = group(rows)
    if openings is not None:
        yield "pure",list(pure(observed,openings))
    epochs = {}
    histories,rates,series,changes,adjusted = [],[],[],[],[]
    for n,m,b in product(f.READERS,study.MODES,f.BUILDS):
        info = dict(readers=n,mode=m,build=b)
        for case in study.CASES:
            seq = [observed[n,m,b,case,e,r] for e,r in product(range(est.N),range(2))]
            paths = "".join(sorted(set("".join(x["paths"] for x in seq))))
            raw = {k:mean(r["elapsed"][k] for r in seq) for k in (*f.ARMS,*VARIANTS)}
            histories.append(dict(**info,case=case,key7_plan=paths,**raw,
                                  cpu_cost=mean(r["backend"]["cost"] for r in seq)))
        for k in FIELDS:
            seq = []
            for e in range(est.N):
                data = [observed[n,m,b,c,e,r][k] for c,r in product(study.CASES,range(2))]
                item = {j:mean(r[j] for r in data) for j in (*f.ARMS,*VARIANTS)}
                seq.append(item)
                if k in ("elapsed","backend"):
                    series.append(dict(**info,metric=k,epoch=e+1,**item))
            epochs[n,m,b,k] = arms = {j:tuple(r[j] for r in seq) for j in seq[0]}
            rates.append(dict(**info,metric=k,**summarize(arms)))
    for n,b,k in product(f.READERS,f.BUILDS,FIELDS):
        even,packed = (epochs[n,m,b,k] for m in study.MODES[:2])
        arms = {a:subtract(packed[a],even[a]) for a in packed}
        changes.append(dict(readers=n,build=b,metric=k,**summarize(arms)))
    for n,m,k in product(f.READERS,study.MODES,FIELDS):
        fixed,known = (epochs[n,m,b,k] for b in f.BUILDS)
        extra = subtract(known["cost"],fixed["cost"])
        shift = subtract(known["saving"],fixed["saving"])
        adjusted.append(dict(readers=n,mode=m,metric=k,diagnostic=mean(known["cost"]),
                             control=mean(fixed["cost"]),**columns("adjusted",extra),
                             **columns("saving_change",shift)))
    yield "rates",rates
    yield "packed_minus_even",changes
    yield "adjusted",adjusted
    yield "histories",histories
    yield "epochs",series
