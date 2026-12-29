"""Differences inside a cluster and across builds with the same positions."""
from collections import defaultdict
from itertools import product

import rotation as f
from rotation import q,study,require
from estimate import mean,columns,subtract
from price_stats import FIELDS,split

ROTATIONS = range(4)
EPOCHS = range(study.EPOCHS)


def group(rows):
    by = {}
    for r in rows:
        key = (r["build"],r["mode"],f.epoch(r["stage"]),r["rotation"],r["case"],r["rep"],r["arm"])
        require(key not in by,"duplicate arm")
        by[key] = r
    axes = f.BUILDS,study.MODES,EPOCHS,ROTATIONS,study.CASES,(0,1),q.ARMS
    require(set(by)==set(product(*axes)),"incomplete rotation")
    return by


def contrast(arms):
    native,pool,fixed,known = (arms[b] for b in f.BUILDS)
    def live(r):
        return (r["B"]+r["D"])/2
    return dict(gross=known["gross"],cost=known["cost"],net=known["saving"],
                control=fixed["cost"],adjusted=known["cost"]-fixed["cost"],
                duplicate=fixed["duplicate"],known_duplicate=known["duplicate"],
                within=fixed["saving"],against_pool=live(pool)-live(fixed),
                against_stock=live(native)-live(fixed),storage=live(native)-live(pool))


def positions(arms):
    by = {}
    for row in arms:
        if row["rotation"] in (0,2) and row["metric"]=="elapsed":
            key = row["build"],row["mode"],row["rotation"],row["epoch"]
            require(key not in by,"duplicate position")
            by[key] = row["B"]-row["D"]
    for b,m in product(f.BUILDS,study.MODES):
        def series(i):
            return tuple(by[b,m,i,e+1] for e in EPOCHS)
        x,y = series(0),series(2)
        label = tuple((a+c)/2 for a,c in zip(x,y))
        position = tuple((a-c)/2 for a,c in zip(x,y))
        for name,seq in (("x",x),("y",y),("label",label),("position",position)):
            yield dict(build=b,mode=m,comparison=name,**columns("value",seq),
                       **{f"e{i}":v for i,v in enumerate(seq,1)})


def tables(rows):
    cells = group(rows)
    arms,comparisons,histories = [],[],[]
    for label in ("all",*ROTATIONS):
        rotations = ROTATIONS if label=="all" else (label,)
        for metric in FIELDS if label=="all" else ("elapsed",):
            effects = defaultdict(list)
            for m in study.MODES:
                for e in EPOCHS:
                    data = {}
                    for b in f.BUILDS:
                        def time(a):
                            return mean(cells[b,m,e,i,c,r,a][metric]
                                        for i,c,r in product(rotations,study.CASES,(0,1)))
                        data[b] = split(*(time(a) for a in q.ARMS))
                        arms.append(dict(rotation=label,mode=m,metric=metric,epoch=e+1,
                                         build=b,**data[b]))
                    for k,v in contrast(data).items():
                        effects[m,k].append(v)
            for k in contrast(data):
                effects["D",k] = subtract(effects["packed",k],effects["even",k])
            for (m,k),v in effects.items():
                comparisons.append(dict(rotation=label,mode=m,metric=metric,comparison=k,
                                        **columns("value",v),
                                        **{f"e{i}":x for i,x in enumerate(v,1)}))
    for c,m in product(study.CASES,study.MODES):
        def time(b,a):
            return mean(cells[b,m,e,i,c,r,a]["elapsed"]
                        for e,i,r in product(EPOCHS,ROTATIONS,(0,1)))
        data = {b:split(*(time(b,a) for a in q.ARMS)) for b in f.BUILDS}
        histories.append(dict(case=c,mode=m,**contrast(data)))
    yield "arms",arms
    yield "positions",list(positions(arms))
    yield "comparisons",comparisons
    yield "histories",histories
