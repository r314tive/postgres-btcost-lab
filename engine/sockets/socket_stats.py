"""Client cost and variation across two orders, paired by whole run."""
from functools import lru_cache
from itertools import product

import sockets as f
from sockets import study,require
from estimate import mean,columns,subtract,paired

RUNS = tuple(range(1,7))
MIX = study.MODES[:2]
CELLS = tuple(product(RUNS,study.CASES,(0,1)))
METRICS = ("elapsed","gap","queue","client","backend","client_wait","backend_wait",
           "slices","polls","monitor")


def runs(x):
    require(len(x)==len(CELLS),"missing order")
    size = 2*len(study.CASES)
    return tuple(mean(x[i:i+size]) for i in range(0,len(x),size))


def disagreement(x):
    require(len(x)==len(CELLS),"missing order")
    pairs = tuple(abs(a-b) for a,b in zip(x[::2],x[1::2]))
    n = len(study.CASES)
    return tuple(mean(pairs[i:i+n]) for i in range(0,len(pairs),n))


def describe(name,x):
    return dict(**columns(name,x),**{f"e{i}":v for i,v in enumerate(x,1)})


def index(rows):
    by = {}
    for r in rows:
        key = (r["code"],r["build"],r["mode"],r["arm"],int(r["stage"][1]),r["case"],r["rep"])
        require(key not in by,"duplicate cell")
        by[key] = r
    axes = range(8),f.BUILDS,MIX,"AB",RUNS,study.CASES,(0,1)
    require(set(by)==set(product(*axes)),"incomplete settings")
    return by


def tables(rows):
    data = index(rows)

    @lru_cache(maxsize=None)
    def series(code,b,m,a="B",metric="elapsed"):
        return tuple(data[code,b,m,a,e,c,r][metric] for e,c,r in CELLS)

    def stock(code,metric):
        return runs(tuple(map(mean,zip(*(series(code,"native",m,"B",metric) for m in MIX)))))

    rates,savings,checks,totals,changes = [],[],[],[],[]
    pooled = {}
    for code,(k,count,method) in enumerate(f.GROUPS):
        info = dict(cpus=k,clients=count,method=method)
        for build,m,a in product(f.BUILDS,MIX,"AB"):
            rates.append(dict(**info,build=build,mode=m,arm=a,
                              **{t:mean(series(code,build,m,a,t)) for t in METRICS}))
        for m in MIX:
            def effect(left,b,target):
                return paired(runs(series(left,b,m)),runs(series(code,target,m)))
            for b in ("native","kpool"):
                diff = effect(code,b,"kfixed")
                savings.append(dict(**info,mode=m,base=b,**diff))
            reference = f.GROUPS.index((k,4,"blocking"))
            for b in ("native","kfixed"):
                diff = effect(reference,"native",b)
                totals.append(dict(**info,mode=m,build=b,**diff))

        values = {t:stock(code,t) for t in ("elapsed","queue","client","backend","gap")}
        for label in ("choice","original","same","adjusted"):
            def saving(m):
                def on(a):
                    return subtract(series(code,"kpool",m,a),series(code,"kfixed",m,a))
                if label=="same":
                    return subtract(series(code,"native",m,"A"),series(code,"native",m,"B"))
                if label=="adjusted":
                    return subtract(on("B"),on("A"))
                return on("B" if label=="choice" else "A")
            x,y = map(saving,MIX)
            d = subtract(y,x)
            values[label] = disagreement(d)
            checks.append(dict(**info,comparison=label,even=mean(x),packed=mean(y),
                               **columns("d",runs(d)),**describe("g",values[label])))
        pooled[code] = info,values
    stock_rows = []
    for _,(info,values) in pooled.items():
        ref = f.GROUPS.index((info["cpus"],4,"poll"))
        for key,x in values.items():
            if key in METRICS:
                stock_rows.append(dict(**info,metric=key,**describe("value",x)))
            if (info["clients"],info["method"])==(4,"poll"):
                continue
            y = pooled[ref][1][key]
            changes.append(dict(**info,metric=key,four=mean(y),here=mean(x),
                                **describe("change",subtract(x,y))))
    yield "rates",rates
    yield "stock",stock_rows
    yield "savings",savings
    yield "interactions",checks
    yield "changes",changes
    yield "combined",totals
