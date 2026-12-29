"""Matched placement and window differences. Keep epochs intact."""
from itertools import product
from functools import lru_cache

import turns as f
from turns import study,require
import estimate as est
from estimate import mean,columns,subtract

MIX = study.MODES[:2]
FIELDS = ("elapsed","gap","cpu","backend","queue","slices","migrations","monitor")
CELLS = tuple(product(range(est.N),study.CASES,(0,1)))


def ordered(rows):
    index = {}
    for r in rows:
        key = ((r["policy"],r["n"]),r["statement"],r["window"],r["build"],r["mode"],
               f.epoch(r["stage"]),r["case"],r["rep"])
        require(key not in index,key)
        index[key] = r
    axes = f.GROUPS,("result","lookup"),(1,8),f.BUILDS,MIX,range(est.N),study.CASES,(0,1)
    require(set(index)==set(product(*axes)),"incomplete comparison")
    return index


def by_epoch(values):
    require(len(values)==len(CELLS),"wrong run count")
    return tuple(mean(values[i:i+24]) for i in range(0,len(values),24))


def by_order(values):
    return mean(abs(x-y) for x,y in zip(values[::2],values[1::2]))


def changes(x,y):
    return dict(one=mean(x),eight=mean(y),**columns("change",subtract(x,y)))


def order_spread(lookup,control):
    """Match the two orders after subtracting Result within each cluster."""
    groups = {"lookup":lookup,"result":control,
              "adjusted":{w:subtract(lookup[w],control[w]) for w in (1,8)}}
    for seq in groups.values():
        require(all(len(s)==len(CELLS) for s in seq.values()),"missing order")
    count = 2*len(study.CASES)
    spans = [(str(i+1),i,i+1) for i in range(est.N)]
    spans.extend((("1-2",0,2),("3-6",2,6)))
    for label,lo,hi in spans:
        base = {}
        for statement,seq in groups.items():
            first,last = (seq[w][lo*count:hi*count] for w in (1,8))
            a,b = by_order(first),by_order(last)
            if statement=="lookup":
                base[1],base[8] = a,b
            yield dict(run=label,statement=statement,d_one=mean(first),d_eight=mean(last),
                       one=a,eight=b,change=b-a,
                       adjustment_one=a-base[1] if statement=="adjusted" else None,
                       adjustment_eight=b-base[8] if statement=="adjusted" else None)


def check_orders(series):
    for g in f.GROUPS:
        def effects(s):
            def saved(w,m):
                return subtract(*(series(g,s,w,b,m,"elapsed") for b in ("kpool","kfixed")))
            return {w:subtract(saved(w,"packed"),saved(w,"even")) for w in (1,8)}
        for r in order_spread(effects("lookup"),effects("result")):
            yield dict(policy=g[0],readers=g[1],**r)


def window_effects(series):
    """How much did changing the window change D? Match before resampling."""
    for g,s,b,k in product(f.GROUPS,("result","lookup"),("native","kpool"),
                            ("elapsed","gap","backend")):
        def saved(w,m):
            obs = (series(g,s,w,build,m,k) for build in (b,"kfixed"))
            return by_epoch(subtract(*obs))
        even,packed = MIX
        info = dict(policy=g[0],readers=g[1],statement=s,base=b,metric=k)
        delta = []
        for label,w in (("one",1),("eight",8)):
            a,z = saved(w,even),saved(w,packed)
            d = subtract(z,a)
            info["even_"+label] = mean(a)
            info["packed_"+label] = mean(z)
            info["d_"+label] = mean(d)
            delta.append(d)
        change = subtract(delta[1],delta[0])
        yield dict(**info,**columns("change",change),
                   **{f"e{i}":x for i,x in enumerate(change,1)})


def tables(rows):
    data = ordered(rows)

    def series(g,s,w,b,m,k):
        return tuple(data[g,s,w,b,m,e,c,r][k] for e,c,r in CELLS)

    @lru_cache(maxsize=None)
    def pooled(g,s,w,b,k):
        return by_epoch(tuple(map(mean,zip(*(series(g,s,w,b,m,k) for m in MIX)))))

    rates,windows,comparisons,interactions,placement,epochs = [],[],[],[],[],[]
    for g,s in product(f.GROUPS,("result","lookup")):
        info = dict(policy=g[0],readers=g[1],statement=s)
        for b,k in product(f.BUILDS,FIELDS):
            x,y = (pooled(g,s,w,b,k) for w in (1,8))
            windows.append(dict(**info,build=b,metric=k,**changes(x,y)))
        for w in (1,8):
            arm = dict(**info,window=w)
            for b,m in product(f.BUILDS,MIX):
                row = dict(**arm,build=b,mode=m)
                for k in FIELDS:
                    seq = by_epoch(series(g,s,w,b,m,k))
                    if k=="elapsed":
                        row.update(columns(k,seq))
                    else:
                        row[k] = mean(seq)
                rates.append(row)
            for b in ("native","kpool"):
                delta = []
                for m in MIX:
                    x,y = (series(g,s,w,v,m,"elapsed") for v in (b,"kfixed"))
                    delta.append(subtract(x,y))
                    effect = est.paired(by_epoch(x),by_epoch(y))
                    comparisons.append(dict(**arm,base=b,mode=m,**effect,
                                            net_s=100*effect["saved"]))
                d = subtract(delta[1],delta[0])
                seq = by_epoch(d)
                interactions.append(dict(**arm,base=b,even=mean(delta[0]),packed=mean(delta[1]),
                                         **columns("d",seq),mean_absolute=by_order(d),
                                         **{f"e{i+1}":v for i,v in enumerate(seq)}))
    for a,b in ((("across",4),("together",4)),(("wide",4),("wide",3))):
        for s,build,k in product(("result","lookup"),f.BUILDS,FIELDS):
            info = dict(first=a[0],n1=a[1],second=b[0],n2=b[1],
                        statement=s,build=build,metric=k)
            x,y = (subtract(pooled(a,s,w,build,k),pooled(b,s,w,build,k)) for w in (1,8))
            placement.append(dict(**info,**changes(x,y)))
            if k in ("elapsed","slices"):
                for i,(u,v) in enumerate(zip(x,y)):
                    epochs.append(dict(**info,epoch=i+1,one=u,eight=v,change=u-v))
    yield "rates",rates
    yield "windows",windows
    yield "savings",comparisons
    yield "interactions",interactions
    yield "placement",placement
    yield "epochs",epochs
    yield "orders",list(check_orders(series))
    yield "window_effects",list(window_effects(series))
