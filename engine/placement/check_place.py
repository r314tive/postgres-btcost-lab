"""Check CPU assignments, observed CPUs, scheduler data and call counts."""
from collections import defaultdict

import make_client
import positions as p
import at_release
from positions import study, width, require
from estimate import mean
from followup import Followup

HERE = p.HERE
SOURCE = p.digest((study.earlier.inputs.OLD/"wire.c").read_bytes()+make_client.program())


def locations(readers,workers,total):
    before = after = stable = stable_same = moves = 0
    for reader,w in zip(readers,workers):
        for j,key in enumerate(("cpus","backend_cpus")):
            start,end,count = w[12+j],w[14+j],w[10+j]
            require(start in reader[key] and end in reader[key],"observed CPU outside mask")
            if len(reader[key])==1:
                require(count==0,"pinned process migrated")
            if start!=end:
                require(count>0,"CPU changed without migration")
            moves += count
        before += w[12]==w[13]
        after += w[14]==w[15]
        if w[10]==w[11]==0:
            stable += 1
            stable_same += w[12]==w[13]
    n = len(workers)
    return dict(migrations=moves/total,together_before=before/n,together_after=after/n,
                stable=stable/n,stable_together=stable_same/n)


def sides(workers):
    # Per-reader loop times. A tie gives each last finisher equal weight.
    require(len(workers)==4,"four readers")
    finish = max(w[2] for w in workers)
    winners = [i for i,w in enumerate(workers) if w[2]==finish]
    times = [(w[2]-w[1])/240_000 for w in workers]
    return dict(ab=mean(times[:2]),cd=mean(times[2:]),
                cd_last=mean(i>=2 for i in winners),ties=int(len(winners)>1),
                packed_last=mean(workers[i][0]==240 for i in winners))


def client(data,stage,job,*,fixture=p,source=SOURCE,split=False):
    case,_,build,rep = job
    e,rank = fixture.epoch(stage),fixture.cases(stage).index(case)
    require((data["profile"],data["rank"],data["epoch"])==(1,rank,e),job)
    require(data["source"]==source and data["libpq"]>=190000,"client")
    cpus = data["cpus"]
    require(len(cpus)==6 and cpus==sorted(set(cpus)) and min(cpus)>=0,"CPU list")
    require(len(data["groups"])==len(fixture.POLICIES),job)
    for code,g in zip(fixture.order(e,rank),data["groups"]):
        policy,n = fixture.POLICIES[code],fixture.readers(code)
        calls = 960//n
        readers = g["workers"]
        label = (stage,job,policy)
        require((g["code"],g["n"],g["calls"],len(readers))==(code,n,calls,n),label)
        routes = [[],[]]
        seen = set()
        for w,reader in enumerate(readers):
            width.add_pid(seen,reader["pid"])
            for j,key in enumerate(("cpus","backend_cpus")):
                require(reader[key]==fixture.allowed(cpus,policy,e,rank,w,j),label)
            require(len(reader["sessions"])==2,label)
            for m,s in enumerate(reader["sessions"]):
                width.add_pid(seen,s["pid"])
                routes[m].append(width.plans(s,calls,build,label))
        design = list(study.design(1,e,rank,n))
        require(len(g["blocks"])==len(design)==16,label)
        blocks = defaultdict(list)
        for block,expected in zip(g["blocks"],design):
            m,a,pair,hot,first,wall,monitor,*workers = block
            require((m,a,pair,hot,first)==expected and len(workers)==n,label)
            require([v[0] for v in workers]==study.counts(n,calls,m,hot),label)
            require(all(type(k) is int and 0<k<240*10**9 for k in (wall,monitor)),label)
            for w,reader in zip(workers,readers):
                require(len(w)==16 and all(type(v) is int and v>=0 for v in w),label)
                require(w[1]<w[2]<=wall and w[3]==reader["sessions"][m]["pid"],label)
                require(min(w[i] for i in (4,6,7,9))>0,"scheduler counters")
            part = width.measure(wall,monitor,workers,960,first)
            part.update(locations(readers,workers,960))
            if fixture is p and n==4:
                part.update(sides(workers))
                part.update(at_release.readings(workers,part["elapsed"]))
            blocks[m,a].append((hot,part))
        require(len(blocks)==4,label)
        for (m,a),seq in sorted(blocks.items()):
            require(len(seq)==4,label)
            if n==4:
                require(sorted(hot for hot,_ in seq)==[0,1,2,3],label)
            row = {k:mean(r[k] for _,r in seq) for k in seq[0][1]}
            if fixture is p and n==1:
                row.update(ab=None,cd=None,cd_last=None,ties=None,packed_last=None)
                row.update(dict.fromkeys(at_release.FIELDS))
            if split:
                for k,parts in (("early",seq[:1]),("later",seq[1:])):
                    row[k] = mean(r["elapsed"] for _,r in parts)
                    row[k+"_queue"] = mean(r["client_wait"]+r["backend_wait"] for _,r in parts)
            # In Half, 0 and 1 are local and 2 and 3 are crossed.
            for j,name in enumerate(("hot_together","hot_across")):
                if fixture is p:
                    for col,key in ((name,"elapsed"),(name+"_last","packed_last")):
                        row[col] = (mean(r[key] for w,r in seq if w//2==j)
                                    if policy=="half" and m==1 else None)
            yield dict(stage=stage,case=case,build=build,rep=rep,n=n,policy=policy,
                       calls=960,mode=study.MODES[m],arm="AB"[a],
                       paths="".join(routes[m]) if a else "U"*n,**row)


def tables(rows):
    import placement_stats
    yield from placement_stats.tables(rows)
    yield from at_release.tables(rows)


if __name__=="__main__":
    Followup(p,"place",client,tables,32,70778880).main()
