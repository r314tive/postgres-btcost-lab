"""Verify the workload, CPU locations and one Sync per full result."""
from collections import defaultdict

import turns as f
import make_turns
import check_place
from turns import study, width, require
from estimate import mean
from evidence import route
from followup import Followup

SOURCE = f.digest((study.earlier.inputs.OLD/"wire.c").read_bytes()+make_turns.program())


def plans(s,build,calls):
    require(s["counts"]==[[[8,5]]*2,[[8+8*calls,5]]*2],"prepared statement counters")
    (control,),(lookup,) = s["plans"]
    a,b = control["Plan"],lookup["Plan"]
    require(all(p["Actual Loops"]==p["Actual Rows"]==1 for p in (a,b)),"one row")
    require(a["Node Type"]=="Result" and "Plans" not in a and "Relation Name" not in a,
            "control must not scan")
    require(("Route" in b)==(build=="kfixed"),"unexpected wrapper")
    path = route(b)
    require(path=="U" or build=="kfixed","unexpected plan")
    return path


def sample(workers,readers,m,wall,monitor,calls,first):
    for w,reader in zip(workers,readers):
        require(len(w)==17 and all(type(v) is int and v>=0 for v in w),"worker record")
        require(w[1]<w[2]<=wall and w[3]==reader["sessions"][m]["pid"],"session clock")
        require(min(w[i] for i in (4,6,7,9))>0,"scheduler counters")
        require(w[16]==calls,"wrong Sync count")
    row = width.measure(wall,monitor,workers,960,first)
    row.update(check_place.locations(readers,workers,960))
    row.update(slices=sum(w[6]+w[9] for w in workers)/960,
               cpu=row["client"]+row["backend"],queue=row["client_wait"]+row["backend_wait"])
    return row


def client(data,stage,job,*,source=SOURCE):
    case,_,build,rep = job
    e,rank = f.epoch(stage),f.cases(stage).index(case)
    require((data["profile"],data["rank"],data["epoch"])==(1,rank,e),job)
    require(data["source"]==source and data["libpq"]>=190000,"client")
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPU list")
    require(len(data["groups"])==len(f.GROUPS),job)
    for code,g in zip(f.order(e,rank),data["groups"]):
        policy,n = f.GROUPS[code]
        calls = 960//n
        readers = g["workers"]
        label = (stage,job,policy,n)
        require((g["code"],g["n"],g["calls"],len(readers))==(code,n,calls,n),label)
        routes = [[],[]]
        seen = set()
        for w,reader in enumerate(readers):
            width.add_pid(seen,reader["pid"])
            for j,key in enumerate(("cpus","backend_cpus")):
                require(reader[key]==f.allowed(cpus,policy,e,rank,w,j),label)
            require(len(reader["sessions"])==2,label)
            for m,s in enumerate(reader["sessions"]):
                width.add_pid(seen,s["pid"])
                routes[m].append(plans(s,build,calls))
        design = list(f.design(e,rank,n))
        require(len(g["blocks"])==len(design)==32,label)
        blocks = defaultdict(list)
        for block,expected in zip(g["blocks"],design):
            m,a,pair,hot,first,wall,monitor,*workers = block
            require((m,a,pair,hot,first)==expected and len(workers)==n,label)
            require([v[0] for v in workers]==study.counts(n,calls,m,hot),label)
            require(all(type(k) is int and 0<k<240*10**9 for k in (wall,monitor)),label)
            blocks[m,a].append(sample(workers,readers,m,wall,monitor,calls,first))
        require(len(blocks)==8,label)
        for (m,a),seq in sorted(blocks.items()):
            require(len(seq)==4,label)
            statement,window = f.ARMS[a]
            row = {k:mean(r[k] for r in seq) for k in seq[0]}
            yield dict(stage=stage,case=case,build=build,rep=rep,n=n,policy=policy,
                       calls=960,mode=study.MODES[m],statement=statement,window=window,
                       paths="".join(routes[m]) if statement=="lookup" else "R"*n,**row)


if __name__=="__main__":
    import turn_stats
    Followup(f,"turns",client,turn_stats.tables,72,119439360).main()
