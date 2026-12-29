"""Matched placement effects, including variation between opposite orders."""

import positions as p
import contrasts as ct
from estimate import mean,columns,subtract
from positions import require

LOCATION = ("migrations","together_before","together_after","stable","stable_together")


def differences(x,y):
    return dict(left=mean(x),right=mean(y),**columns("change",subtract(x,y)))


def average(c,field,mode):
    return tuple(map(mean,zip(*(c.epochs(b,mode,"B",field) for b in p.BUILDS))))


def half(c):
    for build in p.BUILDS+("mean",):
        def series(k):
            return average(c,k,"packed") if build=="mean" else c.epochs(build,"packed","B",k)
        x,y = series("hot_across"),series("hot_together")
        require(all(abs((a+b)/2-v)<1e-8 for a,b,v in zip(x,y,series("elapsed"))),"hot subsets")
        yield dict(build=build,across=mean(x),together=mean(y),**columns("change",subtract(x,y)))


def tables(rows):
    by = {pol:[] for pol in p.POLICIES}
    for r in rows:
        # Use the same four-build, two-mix contrasts as the placement run.
        by[r["policy"]].append(dict(r,stage="p"+r["stage"][1:]))
    cells = {pol:ct.Cell(("pin",pol,p.readers(i),960),by[pol])
             for i,pol in enumerate(p.POLICIES)}
    effects,location,pairs,comparison,noise = [],[],[],[],[]
    for name,c in cells.items():
        effects.extend(c.comparisons())
        for a in ("B","A","B-A"):
            noise.extend(ct.spread(c,a))
        for mode in c.modes:
            fields = ("elapsed","cpu","queue","monitor","gap","last_hot")+LOCATION
            location.append(dict(policy=name,mode=mode,
                                 **{k:mean(average(c,k,mode)) for k in fields}))
        for b in ("kfixed","kplus"):
            for arm in ("B","A","B-A"):
                pairs.append(c.summary("kpool",b,arm))
    for left,right in (("across","together"),("half","together"),("apart","one"),
                       ("four","together"),("wide","four"),("free","one")):
        for k in ("elapsed","cpu","queue","gap","monitor","migrations","stable_together"):
            a,b = cells[left].pooled(k),cells[right].pooled(k)
            comparison.append(dict(first=left,second=right,metric=k,**differences(a,b)))
    yield "placement",comparison
    yield "locations",location
    yield "savings",effects
    yield "interactions",pairs
    yield "spread",noise
    yield "half",list(half(cells["half"]))
