"""Two checks on pairs 2 to 6. Pass a sample that readback has already verified."""
from collections import defaultdict
from itertools import product
from pathlib import Path
import json
import tarfile

from measures import CASES,ORDERS,MIXES,match
from workload import POLICIES,require
from estimate import mean

LAYOUTS = ("three","wide","together")
FOUR = ("wide","together")
BUILDS = ("kpool","kfixed")


def hot_reader(block):
    mode,arm,pair,hot,first,wall,monitor,*workers = block
    require(len(workers)==4 and mode==1 and workers[hot][0]==240,"Packed")
    finish = max(w[2] for w in workers)
    start,done = workers[hot][1:3]
    parts = dict(hot_start=start,hot_loop=done-start,later=finish-done,collect=wall-finish)
    require(min(parts.values())>=0 and sum(parts.values())==wall,"Packed clock")
    return {k:v/960_000 for k,v in parts.items()}


def packed(folder):
    groups = defaultdict(list)
    with tarfile.open(folder/("t"+folder.name+".tar.gz"),"r|gz") as t:
        for item in t:
            if not Path(item.name).stem.isdigit():
                continue
            j = json.load(t.extractfile(item))
            if j["build"] not in BUILDS:
                continue
            for g in j["catalog"]["steps"]["place"]["groups"]:
                layout = POLICIES[g["code"]]
                if layout not in FOUR:
                    continue
                for block in g["blocks"]:
                    if block[0]==1:
                        key = (layout,j["case"],j["rep"],j["build"],"packed","AB"[block[1]])
                        groups[key].append(hot_reader(block))
    require(len(groups)==len(FOUR)*len(CASES)*2*2*2,"Packed observations")
    for key,rows in groups.items():
        require(len(rows)==4,"hot readers")
        yield key,{k:mean(r[k] for r in rows) for k in rows[0]}


def difference(index,layout,case,arm):
    def contrast(mix,field):
        def saving(order):
            def value(b):
                return index[layout,case,order,b,mix,arm][field]
            return value("kpool")-value("kfixed")
        return saving(0)-saving(1)
    def change(field):
        return contrast("packed",field)-contrast("even",field)
    total = change("elapsed")
    sign = (total>0)-(total<0)
    out = {k:sign*change(k) for k in ("start","work","gap","reply")}
    match(sum(out.values()),abs(total))
    out.update(packed=sign*contrast("packed","elapsed"),even=-sign*contrast("even","elapsed"))
    match(out["packed"]+out["even"],abs(total))
    names = ("hot_start","hot_loop","later","collect")
    if layout in FOUR:
        terms = {k:sign*contrast("packed",k) for k in names}
        match(sum(terms.values()),out["packed"])
        out.update(terms)
    else:
        out.update(dict.fromkeys(names))
    return dict(scatter=abs(total),**out)


def decomposition(rows,extra):
    index = {(r["policy"],r["case"],r["rep"],r["build"],r["mode"],r["arm"]):r
             for r in rows if r["policy"] in LAYOUTS and r["build"] in BUILDS}
    require(len(index)==len(LAYOUTS)*len(CASES)*2*2*2*2,"placement groups")
    for key,parts in extra:
        match(index[key]["elapsed"],sum(parts.values()))
        index[key] = index[key]|parts
    for layout,arm in product(LAYOUTS,"BA"):
        cases = [difference(index,layout,c,arm) for c in CASES]
        yield dict(layout=layout,arm=arm,**{
            k:mean(r[k] for r in cases) if cases[0][k] is not None else None for k in cases[0]})


def exchange(a,t):
    """Two orders, each already expressed as Packed minus Even."""
    require(len(a)==len(t)==2,"orders")
    first,second = a[0]-t[0],a[1]-t[1]
    other,last = a[1]-t[0],a[0]-t[1]
    match(first+second,other+last)
    same,swapped = abs(first-second),abs(other-last)
    return dict(change=(first+second)/2,same=same,swapped=swapped,reduction=swapped-same)


def rotations(rows):
    index = {(r["case"],r["rep"],r["mode"],r["arm"],r["rotation"]):r["elapsed"]
             for r in rows if r["build"]=="kfixed" and r["mode"] in MIXES}
    require(len(index)==len(CASES)*2*2*4*4,"rotation groups")
    cases = defaultdict(list)
    for c in CASES:
        def change(arms):
            def value(order,mix):
                return mean(index[c,order,mix,a,i] for a in arms for i in range(4))
            return [value(r,"packed")-value(r,"even") for r in ORDERS]
        cases["live"].append(exchange(change("A"),change("BD")))
        cases["duplicate"].append(exchange(change("B"),change("D")))
    for name,pairs in cases.items():
        yield dict(comparison=name,**{k:mean(r[k] for r in pairs) for k in pairs[0]})


def tables(folder,samples,vectors):
    pieces,pairings = [],[]
    for i,sample in enumerate(samples[1:]):
        require(sample.name==str(i+1),"schedule")
        for r in decomposition(sample.placement,packed(folder/sample.name)):
            key = ("placement",r["layout"],"difference","scatter_"+r["arm"])
            match(r["scatter"],vectors[key][i])
            pieces.append(dict(round=sample.name,**r))
        for r in rotations(sample.rotation):
            measure = "within" if r["comparison"]=="live" else "duplicate"
            match(r["change"],vectors["rotation","elapsed","difference",measure][i])
            pairings.append(dict(round=sample.name,**r))
    require(len(pieces)==36 and len(pairings)==12,"six runs")
    return pieces,pairings
