"""Verify the four arms, the timing and the path counters."""
from collections import defaultdict
from math import fsum

import fixture as f
import make_known
from followup import Followup
from fixture import study, width, require
from evidence import route

SOURCE = f.source()
ADDED = {"kknown":make_known.patch()}
METERS = ("Choose 7","Choose 8","Replay 7","Replay 8")
OPENS = tuple(k[:-1]+"opens V "+k[-1] for k in METERS)


def paths(s,build,calls,sevens):
    require(s["counts"]==[[[8,5],[11,5]],[[8+4*calls,5],[11+12*calls,5]]],
            "prepared statement counters")
    plans = []
    for (node,) in s["plans"]:
        p = node["Plan"]
        require(p["Actual Loops"]==p["Actual Rows"]==1,"one result")
        plans.append(p)
    a,hot,cold,ch,cc,after = plans
    require("Route" not in a and route(a)=="U","A must be unwrapped")
    if build in ("kpool","native"):
        require(all("Route" not in p and route(p)=="U" and
                    not set(METERS+OPENS).intersection(p) for p in plans),"expected U")
        return "U"
    require(all("Route" in p for p in plans[1:]),"lost generic wrapper")
    require(route(cold)==route(cc)=="U","changed cold path")
    require(route(hot)==route(ch)==route(after),"changed hot path")
    for p in plans[1:]:
        replay = build=="kknown" and (p is ch or p is cc)
        require((p["Decision"]=="recorded path")==replay,"wrong replay arm")
        if replay:
            require(p["Probe B"]==0 and p["First TIDs"]==p["V TIDs"]==-1,"unwanted probe")
        if build=="kknown":
            expected = (0,0,0,0)
            if p is after:
                eights = 4*calls-sevens
                expected = (2*sevens,2*eights,sevens,eights)
            require(tuple(p[k] for k in METERS)==expected,"wrong per-key counters")
            for j,k in enumerate(OPENS):
                value = p[k]
                require(type(value) is int and 0<=value<=expected[j],"invalid V count")
                if route((hot,cold)[j%2])=="V":
                    require(value==expected[j],"V path without open")
                elif j>=2:
                    require(value==0,"V opened on replay of U")
        else:
            require(not set(METERS+OPENS).intersection(p),"diagnostic on kfixed")
    return route(hot)


def client(data,stage,job,*,fixture=f,source=SOURCE):
    case,_,build,rep = job
    rank = fixture.cases(stage).index(case)
    e = fixture.epoch(stage)
    require((data["rank"],data["epoch"])==(rank,e),job)
    require(data["source"]==source and data["libpq"]>=190000,"client")
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPU list")
    order = fixture.order(e,rank)
    require(len(data["groups"])==len(order),job)
    for group,setting in zip(data["groups"],order):
        if fixture is f:
            n,shift,extra = setting,0,{}
            require("rotation" not in group,"unexpected rotation")
        else:
            require(group["rotation"]==setting,"wrong rotation")
            n,shift,extra = 4,setting,dict(rotation=setting)
        calls = 960//n
        readers = group["workers"]
        label = (stage,job,n)
        require(group["n"]==n==len(readers) and group["calls"]==calls,label)
        seen = set()
        routes = [[] for _ in study.MODES]
        counts = [[0]*8 for _ in study.MODES]
        for w,reader in enumerate(readers):
            width.add_pid(seen,reader["pid"])
            require(len(reader["sessions"])==4,label)
            for m,s in enumerate(reader["sessions"]):
                width.add_pid(seen,s["pid"])
                sevens = sum(study.counts(n,calls,m,(rank+2*e+t)%n)[w] for t in range(4))
                routes[m].append(paths(s,build,calls,sevens))
                if build=="kknown":
                    after = s["plans"][-1][0]["Plan"]
                    for j,k in enumerate(METERS+OPENS):
                        counts[m][j] += after[k]
        design = [(m,(a+shift)%4,i,h,t) for m,a,i,h,t in f.design(e,rank,n)]
        require(len(group["blocks"])==len(design)==64,label)
        blocks = defaultdict(list)
        for block,expected in zip(group["blocks"],design):
            m,a,pair,hot,first,wall,monitor,*workers = block
            require((m,a,pair,hot,first)==expected and len(workers)==n,label)
            require([v[0] for v in workers]==study.counts(n,calls,m,hot),label)
            require(all(type(k) is int and 0<k<240*10**9 for k in (wall,monitor)),label)
            for trace in workers:
                require(len(trace)==6 and all(type(x) is int and x>=0 for x in trace),label)
                _,start,end,cpu,wait,slices = trace
                require(start<end<=wall and cpu>0 and slices>0,label)
            part = width.measure(wall,0,workers,960,first)
            part["backend"] = sum(w[3] for w in workers)/960000
            part["queue"] = sum(w[4] for w in workers)/960000
            part["monitor"] = monitor/960000
            blocks[m,a].append(part)
        require(len(blocks)==16,label)
        for (m,a),rows in sorted(blocks.items()):
            require(len(rows)==4,label)
            yield dict(stage=stage,case=case,build=build,rep=rep,n=n,**extra,
                       mode=study.MODES[m],arm=f.ARMS[a],paths="".join(routes[m]),
                       **{k:(v if a==1 and build=="kknown" else None)
                          for k,v in zip(METERS+OPENS,counts[m])},
                       **{k:fsum(r[k] for r in rows)/4 for k in rows[0]})


def openings(rows,readers=f.READERS,repeats=12):
    by = defaultdict(list)
    for x in rows:
        if x["build"]=="kknown" and x["arm"]=="B":
            by[x["case"],x["n"],x["mode"]].append(x)
    require(len(by)==len(study.CASES)*len(readers)*len(study.MODES),"opening groups")
    for (case,n,m),seq in sorted(by.items()):
        require(len(seq)==repeats and n in readers,"opening observations")
        k7,k8,r7,r8,o7,o8,v7,v8 = [sum(x[k] for x in seq) for k in METERS+OPENS]
        require(k7+k8==960*8*repeats and r7+r8==960*4*repeats,"exposure")
        require(o7>=2*v7 and o8>=2*v8,"selection counts")
        yield dict(case=case,readers=n,mode=m,live7=k7,open7=o7,choose7=2*v7,
                   decline7=o7-2*v7,live8=k8,open8=o8,choose8=2*v8,decline8=o8-2*v8,
                   replay7=r7,replay8=r8)


def tables(rows):
    import price_stats
    counts = list(openings(rows))
    yield "openings",counts
    yield from price_stats.tables(rows,counts)


if __name__=="__main__":
    Followup(f,"price",client,tables,48,53084160,ADDED).main()
