"""Reproduce the price charged to each arm and time all seven alternatives."""
import random,sys
from statistics import median
from collections import defaultdict
if __package__:from . import tid_client as c
else:import tid_client as c
d=c.d
hp=d.hp
t=c.t
ARMS=c.ARMS
NAMES=c.NAMES
def jobs():
    for tag,q in d.stream():yield tag,dict(q,order=NAMES,reps=7)
def render(q):
    rng=random.Random(q['tag']+'all-costs')
    lines=[c.COLLECT,"LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';",
           "SET LOCAL plan_cache_mode=force_custom_plan;",
           "PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;"]
    labels=[['collect',None,None,None]]
    for i in range(-1,q['reps']):
        seq=[(a,j)for a in q['arms']for j in range(1,9)]
        rng.shuffle(seq)
        lines+=["SET LOCAL application_name='lab_off';"]
        for a,j in seq:
            lines+=['SET LOCAL lab.path=%d;'%hp.d.c.ACT.index(a),hp.d.c.pt.ld.EXPLAIN+'EXECUTE probe('+hp.d.v.p.s.bind(q,j)+');']
            labels.append(['off',a,j,i])
    for arm in ARMS[1:]:
        lines+=["SET LOCAL application_name='lab_"+arm+"';"]
        for i in (-1,0):
            for a in ('a','ba','native'):
                lines+=['SET LOCAL lab.path=%d;'%hp.d.c.ACT.index(a)]
                for j in range(1,9):
                    lines+=[hp.d.c.pt.ld.EXPLAIN+'EXECUTE probe('+hp.d.v.p.s.bind(q,j)+');']
                    labels.append([arm,a,j,i])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return d.fixture(q),hp.p.keys(q,'\n'.join(lines)+'\n'),labels
def cases():
    for tag,x in t.cases('tid_plan',jobs,render):
        q=x['params'];z=defaultdict(list);price={}
        for (arm,a,k,i),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if k is None:
                occ=c.verify_mcv(x,doc['Plan'])
                continue
            u=hp.p.p.s.h.s.measure(doc,a,1)
            if i>=0:
                z[arm,k,a].append(u)
                if a=='ba':
                    child,=doc['Plan']['Plans']
                    assert u['exact']==occ[k-1] and u['lossy']==0
                    assert child['Plan Rows']==child['Actual Rows']==q['sizes'][k-1]
                    j=child['Total Cost']
                    assert price.setdefault(k,j)==j
        assert len(z)==8*(8+3*(len(ARMS)-1))
        for (arm,k,a),rr in z.items():
            assert len(rr)==(q['reps']if arm=='off'else 1)
            assert len({(u['path'],u['cost'],u['n'],u['b'])for u in rr})==1
            v=rr[0]
            assert v['b']==z['off',k,v['path']][0]['b']
        yield tag,x,z,price,occ
def report(xs):
    print(ARMS)
    for panel in ('witness','tid_grid','tid_tail','fan','long',8,32,None):
        rr=[r for r in (xs if panel=='witness' else c.fresh(xs)) if panel is None or panel in (r[1]['params']['panel'],r[1]['params']['block'])]
        if not rr:continue
        vals={a:[]for a in ARMS}
        for tag,x,z,price,occ in rr:
            for k in range(1,9):
                times={path:median(v['us']for v in z['off',k,path])for path in x['params']['arms'][1:]}
                for arm in ARMS:
                    u=z[arm,k,'native'][0]
                    vals[arm].append((times[u['path']],min(times.values()),u['b'],tag,k,u['path']))
        print(panel,len(rr),'us',[int(sum(r[0]for r in rows))for rows in vals.values()],'B',[sum(r[2]for r in rows)for rows in vals.values()])
        if panel is None:
            for a,v in vals.items():print(a,max((round(u/b,3),t,k,p,u,b)for u,b,_,t,k,p in v))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
