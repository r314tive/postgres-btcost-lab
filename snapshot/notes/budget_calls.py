"""Client-side validation and latency for budget_paths, no EXPLAIN.
Each assembly is restarted in mirror order. The first cycle is warmup.
"""
import sys,inspect
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import budget_paths as p
else:import budget_paths as p
NAMES=p.NAMES
t=p.t
ARMS=p.ARMS
MODES=p.MODES
def jobs():yield from p.sample(True)
render=p.batch
def cases():
    for tag,x in t.cases('budget_calls',jobs,render):
        q=x['params'];z=defaultdict(list);counts=defaultdict(list)
        assert q['order']==q['order'][::-1] and sorted(q['order'][:2])==sorted(NAMES)
        for j,r in enumerate(x['parts']):
            for (mode,k,i,key,n),doc in zip(x['labels'],r['plans'],strict=True):
                u=doc['Plan']
                if key=='check':
                    assert u['C']+u['G']==n and (u['C']>=5 if mode=='auto'else u[mode[0].upper()]==n)
                    counts[r['v'],mode,k].append(u['G'])
                else:
                    assert u['n']==n and u['ns']>0
                    if i>=0:z[r['v'],mode,k,key,j//2,i].append(u['ns']/1000)
        yield tag,x,z,counts
def table(xs,v,mode,half=(0,1),episode=False):
    for tag,x,z,cc in xs:
        q=x['params']
        keys=list(dict.fromkeys(r[0]for r in p.params(q)[1]))
        runs=q['runs']
        if episode:
            yield tag,'all',[median([sum(sum(z[v,mode,k,key,j,i])for key in keys)for j in half for i in range(runs)])for k in ARMS]
        else:
            for key in keys:
                yield tag,key,[median([a for j in half for i in range(runs)for a in z[v,mode,k,key,j,i]])for k in ARMS]
def report(xs):
    print(list(ARMS))
    for plate in ('alias','budget'):
        sel=[r for r in xs if r[1]['params']['plate']==plate]
        if not sel:continue
        for v in NAMES:
            for mode in MODES:
                scores=[row for _,_,row in table(sel,v,mode,episode=True)]
                print(plate,v,mode,[round(sum(rr))for rr in zip(*scores)],'R',
                     [round(max(row[k]/min(row)for row in scores),2)for k in range(len(ARMS))])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(p.old.w.guest),globals());guest()
    else:report(list(cases()))
