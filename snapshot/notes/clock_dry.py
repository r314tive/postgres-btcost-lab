"""Falsification of planning reads as a cache oracle. Prime only the plans."""
from collections import defaultdict,Counter
import sys,inspect
if __package__:
    from . import clock_shift as g
else:import clock_shift as g
t=g.t
SEP=g.SEP
NAMES=g.NAMES
def jobs():
    for tag,q in g.jobs():
        if q['case'] in (1,3,8,10):yield tag,dict(q,suite='dry')
def render(q):
    load,probe,labels=g.render(q)
    scripts=[];targets=[]
    for j,ch in enumerate(probe.split(SEP)):
        ln=next(l for l in ch.splitlines() if l.startswith(g.s.c.pt.ld.EXPLAIN))
        dry=ln.replace(g.s.c.pt.ld.EXPLAIN,'EXPLAIN (BUFFERS, SUMMARY, FORMAT JSON) ')
        scripts.append(ch.replace(ln,dry+'\n'+dry+'\n'+ln,1))
        first=labels[4*j]
        targets+=[[*first[:4],k,first[-1]]for k in (-2,-1)]+labels[4*j:4*j+4]
    return load,SEP.join(scripts),targets
def cases():
    for tag,x in t.cases('clock_dry',jobs,render):
        z=defaultdict(list);counts=Counter()
        for (k,a,i,j,step,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            counts[step,doc['Planning']['Shared Read Blocks']>0]+=1
            if step<0:continue
            r=g.s.measure(doc,'native',n)
            assert bool(r['reads'])==(step==0)
            z[k,a,step==0].append(r)
        yield tag,x,z,counts
def report():
    vals=[];tot=Counter()
    for tag,x,z,c in cases():
        tot+=c
        for k in g.h.d.keys(x['params']):
            path=tuple(z[k,a,False][0]['path']for a in g.POLICIES)
            cost=tuple(g.med(z[k,a,b])for b in (False,True)for a in g.POLICIES)
            if k=='empty':print(tag,path,cost)
            vals.append(cost)
    print('planning reads',tot)
    print(len(vals),tuple(map(sum,zip(*vals))))
    return tot,vals
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(g.cold.guest),globals())
        guest()
    else:report()
