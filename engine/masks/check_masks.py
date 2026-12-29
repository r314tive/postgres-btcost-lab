"""Repeat the socket test with twelve combinations of CPU and reader counts."""
from functools import partial
from itertools import product

import masks as f
import check_place
from masks import study,require
from estimate import mean,columns,subtract
from followup import Followup

SOURCE = f.digest((study.earlier.inputs.OLD/"wire.c").read_bytes()+f.program())
client = partial(check_place.client,fixture=f,source=SOURCE,split=True)
CASES = study.CASES
EPOCHS = tuple(range(1,7))
MODES = study.MODES[:2]
PHASES = ("elapsed","early","later")


def index(rows):
    by = {}
    for r in rows:
        key = (int(r["policy"][0]),r["n"],r["build"],r["arm"],r["mode"],
               int(r["stage"][1]),r["case"],r["rep"])
        require(key not in by,"duplicate observation")
        require(abs(r["elapsed"]-(r["early"]+3*r["later"])/4)<1e-8,"time by pair")
        by[key] = dict(r,queue=r["client_wait"]+r["backend_wait"],cpu=r["client"]+r["backend"])
    axes = f.CPUS,range(1,5),f.BUILDS,"AB",MODES,EPOCHS,CASES,(0,1)
    require(set(by)==set(product(*axes)),"incomplete mask grid")
    return by


def stock(cell,k):
    return tuple(mean(cell["native","B",m,e,c,r][k]
                      for c,r,m in product(CASES,(0,1),MODES)) for e in EPOCHS)


def by_epoch(values):
    return tuple(mean(values[i:i+24]) for i in range(0,len(values),24))


def by_order(values):
    require(len(values)==2*len(CASES)*len(EPOCHS),"incomplete pair of orders")
    pairs = tuple(abs(x-y) for x,y in zip(values[::2],values[1::2]))
    n = len(CASES)
    return tuple(mean(pairs[i:i+n]) for i in range(0,len(pairs),n))


def comparison(cell,a,key):
    require(a in ("A","B","B-A"),"statement")
    def time(build,m,e,c,r):
        def read(arm):
            return cell[build,arm,m,e,c,r][key]
        return read("B")-read("A") if a=="B-A" else read(a)
    def saved(m):
        return tuple(time("kpool",m,e,c,r)-time("kfixed",m,e,c,r)
                     for e,c,r in product(EPOCHS,CASES,(0,1)))
    x,y = map(saved,MODES)
    d = subtract(y,x)
    g = by_order(d)
    row = dict(arm=a,pairs={"elapsed":"all","early":"1","later":"2-4"}[key],
               **columns("even",by_epoch(x)),**columns("packed",by_epoch(y)),
               **columns("d",by_epoch(d)),mean_absolute=mean(g))
    return row,g


def same_plan(cell):
    """Use only the two statement names on unmodified PostgreSQL."""
    def apparent(m):
        return tuple(cell["native","A",m,e,c,r]["elapsed"]-cell["native","B",m,e,c,r]["elapsed"]
                     for e,c,r in product(EPOCHS,CASES,(0,1)))
    even,packed = map(apparent,MODES)
    delta = subtract(packed,even)
    d,g = by_epoch(delta),by_order(delta)
    return dict(**columns("even",by_epoch(even)),**columns("packed",by_epoch(packed)),
                **columns("d",d),mean_absolute=mean(g),next_five=mean(g[1:]),
                **{f"d{i}":v for i,v in enumerate(d,1)},
                **{f"g{i}":v for i,v in enumerate(g,1)})


def spread(disagreement):
    """Match the same reader increment with two more CPUs, when available."""
    for k,a in product(f.CPUS,"BA"):
        n = k//2
        x,y = (disagreement[k,j,a] for j in (n,n+1))
        change = subtract(y,x)
        row = dict(arm=a,cpus=k,before=n,after=n+1,first=mean(x),second=mean(y),
                   **columns("change",change),**{f"e{i}":v for i,v in enumerate(change,1)})
        if k+2 in f.CPUS:
            u,v = (disagreement[k+2,j,a] for j in (n,n+1))
            other = subtract(v,u)
            row.update(other_cpus=k+2,other_first=mean(u),other_second=mean(v),
                       **columns("other_change",other),**columns("difference",subtract(change,other)))
        else:
            for field in ("other_cpus","other_first","other_second","other_change","other_change_lo",
                          "other_change_hi","difference","difference_lo","difference_hi"):
                row[field] = None
        yield row


def tables(rows):
    by = index(rows)
    rates,interactions,edges,same = [],[],[],[]
    adjusted = []
    g = {}
    for k in f.CPUS:
        for n in range(1,5):
            cond = dict(cpus=k,readers=n)
            cell = {key[2:]:v for key,v in by.items() if key[:2]==(k,n)}
            same.append(dict(**cond,**same_plan(cell)))
            for metric in ("queue","cpu","elapsed","gap","monitor","migrations","together_before",
                           "together_after","early","later","early_queue","later_queue"):
                seq = stock(cell,metric)
                rates.append(dict(**cond,metric=metric,**columns("value",seq),
                                  **{f"e{i}":v for i,v in enumerate(seq,1)}))
                if metric=="queue":
                    if n==k//2:
                        before = seq
                    if n==k//2+1:
                        edges.append(dict(cpus=k,at=n-1,above=n,first=mean(before),second=mean(seq),
                                          **columns("change",subtract(seq,before))))
            adjusted.append(dict(**cond,**comparison(cell,"B-A","elapsed")[0]))
            for a,key in product("BA",PHASES):
                result,seq = comparison(cell,a,key)
                interactions.append(dict(**cond,**result))
                if key=="elapsed":
                    g[k,n,a] = seq
    yield "stock",rates
    yield "same",same
    yield "adjusted",adjusted
    yield "boundaries",edges
    yield "interactions",interactions
    yield "spread",list(spread(g))


if __name__=="__main__":
    Followup(f,"masks",client,tables,48,79626240).main()
