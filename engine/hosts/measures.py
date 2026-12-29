"""Reduce one complete schedule at a time. Positive savings favour the rule."""
from collections import defaultdict
from itertools import product
from math import isclose

import workload as w
from workload import study,require
from estimate import mean
from rotate_stats import contrast
from price_stats import split

MIXES = ("even","packed")
CASES = study.CASES
ORDERS = (0,1)


def indexed(rows,keys,axes):
    table = {tuple(r[k] for k in keys):r for r in rows}
    require(len(rows)==len(table) and set(table)==set(product(*axes)),"incomplete or duplicate cells")
    return table


def match(a,b):
    require(isclose(a,b,abs_tol=1e-8),"accounting identity")


def gap_and_scatter(fwd,rev):
    require(len(fwd)==len(rev)==len(CASES),"pairs")
    return (mean(fwd+rev),mean(abs(x-y) for x,y in zip(fwd,rev)))


def placement(rows):
    by = indexed(rows,("policy","case","rep","mode","build","arm"),
                 (w.POLICIES,CASES,ORDERS,MIXES,w.BUILDS,"AB"))
    result = {}
    detail = []
    for layout in w.POLICIES:
        groups = defaultdict(list)
        for c,o in product(CASES,ORDERS):
            def value(b,m,a="B",field="elapsed"):
                return by[layout,c,o,m,b,a][field]

            def saving(m,a="B",base="kpool",field="elapsed"):
                return value(base,m,a,field)-value("kfixed",m,a,field)

            for mix in MIXES:
                for b in w.BUILDS:
                    groups[mix,b].append(value(b,mix))
                groups[mix,"rule"].append(saving(mix))
                groups[mix,"stock"].append(saving(mix,base="native"))
                groups[mix,"table"].append(value("native",mix)-value("kplus",mix))
                groups[mix,"control"].append(saving(mix,"A"))
                groups[mix,"within"].append(value("kfixed",mix,"A")-value("kfixed",mix))
                for key in ("backend","client","gap","work","start","reply"):
                    groups[mix,key+"_saved"].append(saving(mix,field=key))
                for key in ("backend","client","gap","client_wait","backend_wait",
                            "together_before","together_after","migrations","stable","last_hot"):
                    groups[mix,"native_"+key].append(value("native",mix,field=key))
            diff = {a:saving("packed",a)-saving("even",a) for a in "AB"}
            detail.append(dict(layout=layout,case=c,order=o,even=saving("even"),packed=saving("packed"),
                               change=diff["B"],control=diff["A"]))
        for (m,field),x in groups.items():
            require(len(x)==24,"placements")
            result[layout,m,field] = mean(x)
        for m in MIXES:
            match(result[layout,m,"rule"],sum(result[layout,m,k+"_saved"]
                                               for k in ("gap","work","start","reply")))
        a,b = (groups["packed",k] for k in ("control","rule"))
        c,d = (groups["even",k] for k in ("control","rule"))
        for arm,x in (("A",[u-v for u,v in zip(a,c)]),("B",[u-v for u,v in zip(b,d)])):
            change,scatter = gap_and_scatter(x[::2],x[1::2])
            result[layout,"difference","change_"+arm] = change
            result[layout,"difference","scatter_"+arm] = scatter
            result[layout,"difference","forward_"+arm] = mean(x[::2])
            result[layout,"difference","reverse_"+arm] = mean(x[1::2])
    for name,left,right in (("cross4","across","together"),("split1","apart","one")):
        for m in MIXES:
            for field in ("native","kpool","kfixed","kplus","native_backend","native_client"):
                result[name,m,field] = result[left,m,field]-result[right,m,field]
    return result,detail


def rotation(rows):
    by = indexed(rows,("case","rep","mode","build","rotation","arm"),
                 (CASES,ORDERS,study.MODES,w.y.BUILDS,range(4),"ABCD"))
    result = {}
    detail = []
    for m in study.MODES:
        for field in ("elapsed","backend","gap"):
            groups = defaultdict(list)
            for c in CASES:
                arms = {}
                for b in w.y.BUILDS:
                    def value(a):
                        return mean(by[c,o,m,b,i,a][field] for i,o in product(range(4),ORDERS))
                    arms[b] = split(*map(value,"ABCD"))
                effects = contrast(arms)
                for b,v in arms.items():
                    effects[b] = (v["B"]+v["D"])/2
                for k,v in effects.items():
                    groups[k].append(v)
                if field=="elapsed":
                    detail.append(dict(case=c,mix=m,**effects))
            for k,values in groups.items():
                result[field,m,k] = mean(values)
            def get(k):
                return result[field,m,k]
            match(get("gross")-get("cost"),get("net"))
            match(get("cost")-get("control"),get("adjusted"))
            match(get("against_stock"),get("against_pool")+get("storage"))
    for field,m,key in list(result):
        if m=="even":
            result[field,"difference",key] = result[field,"packed",key]-result[field,m,key]
    return result,detail


def pgbench(data):
    require(len(data)==2,"directions")
    result = {}
    for i,run in enumerate(data):
        x,y,u,v = w.pgbench.rates(run)
        for k,r in zip(("same","other","gap","same_startup","other_startup","gap_startup"),
                       (x,y,y-x,u,v,v-u)):
            result["select1",str(i),k] = r
    for _,side,k in list(result):
        if side=="0":
            result["select1","both",k] = mean(result["select1",j,k] for j in ("0","1"))
    return result


def summarize(sample):
    require(sample.name in w.ROUNDS[1:],"exclude controls")
    raw,by_order = placement(sample.placement)
    cost,by_case = rotation(sample.rotation)
    obs = {}
    for protocol,rows in (("placement",raw),("rotation",cost),("pgbench",pgbench(sample.pgbench))):
        obs.update({(protocol,*k):v for k,v in rows.items()})
    return obs,by_order,by_case
