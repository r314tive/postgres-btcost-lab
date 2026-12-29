"""Verify four logical streams, their owners and each Workbench result."""
from collections import defaultdict

import sockets as f
from sockets import study,width,require
from estimate import mean
from followup import Followup

SECOND = frozenset("below both broad long many middle small".split())
SOURCE = f.digest((study.earlier.inputs.OLD/"wire.c").read_bytes()+f.program())


def assignments(readers,cpus,count,build,label):
    seen = set()
    routes = [[],[]]
    require(len(readers)==4,"connections")
    for w,reader in enumerate(readers):
        if w<count:
            width.add_pid(seen,reader["pid"])
        else:
            require(reader["pid"]==readers[w%count]["pid"],"wrong client")
        require(reader["cpus"]==cpus,"CPU mask")
        require(len(reader["sessions"])==2,"warm mixes")
        for m,s in enumerate(reader["sessions"]):
            width.add_pid(seen,s["pid"])
            routes[m].append(width.plans(s,240,build,label))
    require(len(seen)==count+8,"process count")
    return routes


def sample(workers,readers,m,hot,first,wall,monitor,count,method):
    require(len(workers)==4 and all(type(v) is int and 0<v<240*10**9
                                    for v in (wall,monitor)),"timer")
    require([w[0] for w in workers]==study.counts(4,240,m,hot),"key counts")
    for i,w in enumerate(workers):
        require(len(w)==13 and all(type(v) is int and v>=0 for v in w),"format")
        require(w[1]<w[2]<=wall and w[3]==readers[i]["sessions"][m]["pid"],"session clock")
        require(w[10]==w[11]==240,"completed calls")
        require(w[7]>0 and w[9]>0,"backend counters")
        if i<count:
            require(w[4]>0 and w[6]>0,"client counters")
        else:
            require(w[4:7]==[0,0,0],"counted a client twice")
        if method=="poll" and i<count:
            require(w[12]>=240,"missing poll")
        else:
            require(w[12]==0,"unexpected poll")
    r = width.measure(wall,monitor,workers,960,first)
    # A client can own several streams. Only its first stream carries
    # its counters. Never attribute all its CPU time to one last reply.
    return dict(elapsed=r["elapsed"],gap=r["gap"],monitor=r["monitor"],
                client=r["client"],backend=r["backend"],
                queue=r["client_wait"]+r["backend_wait"],
                client_wait=r["client_wait"],backend_wait=r["backend_wait"],
                slices=sum(w[6]+w[9] for w in workers)/960,
                polls=sum(w[12] for w in workers)/960)


def client(data,stage,job):
    case,_,build,rep = job
    e,rank = f.epoch(stage),f.cases(stage).index(case)
    require((data["profile"],data["rank"],data["epoch"])==(1,rank,e),job)
    require(data["source"]==SOURCE and data["libpq"]>=190000,"client")
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPU list")
    require(len(data["groups"])==len(f.GROUPS),"settings")
    design = list(study.design(1,e,rank,4))
    for code,g in zip(f.order(e,rank),data["groups"]):
        k,count,method = f.GROUPS[code]
        label = (stage,job,code)
        require((g["code"],g["n"],g["calls"],g["clients"],g["blocking"])==
                (code,4,240,count,int(method=="blocking")),label)
        expected = width.allowed(cpus,"wide" if k==6 else "four",rank,e,0)
        readers = g["workers"]
        routes = assignments(readers,expected,count,build,label)
        if stage!="zcheck" or build!="kfixed":
            key7 = "V" if build=="kfixed" and case in SECOND else "U"
            require(routes==[[key7]*4]*2,"unexpected plan for key 7")
        require(len(g["blocks"])==len(design)==16,label)
        parts = defaultdict(list)
        for block,spec in zip(g["blocks"],design):
            m,a,pair,hot,first,wall,monitor,*workers = block
            require((m,a,pair,hot,first)==spec,label)
            parts[m,a].append(sample(workers,readers,m,hot,first,wall,monitor,count,method))
        require(len(parts)==4,label)
        for (m,a),seq in sorted(parts.items()):
            require(len(seq)==4,label)
            yield dict(stage=stage,case=case,build=build,rep=rep,code=code,
                       cpus=k,clients=count,method=method,mode=study.MODES[m],arm="AB"[a],
                       paths="".join(routes[m]) if a else "UUUU",
                       **{k:mean(r[k] for r in seq) for k in seq[0]})


if __name__=="__main__":
    import socket_stats
    Followup(f,"sockets",client,socket_stats.tables,32,53084160).main()
