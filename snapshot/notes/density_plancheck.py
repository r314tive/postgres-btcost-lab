"""Verify the generic route separately on the same fixtures, with no loaded hook."""
import sys
from statistics import median
from collections import defaultdict
if __package__:from . import density_repeat as r
else:import density_repeat as r
l=r.l
t=r.t
NAMES=r.NAMES
def jobs():
    for tag,q in r.jobs():
        yield tag,dict(q,order=q['order'][:2],reps=5,arms=['native'])
def render(q):
    probe,labels=l.e.p.batch(q)
    probe='\n'.join(line for line in probe.splitlines()if not line.startswith(('LOAD','SET LOCAL lab.path')))+'\n'
    return l.e.fixture(q),probe.replace('force_custom_plan','force_generic_plan'),labels
def cases():
    for tag,x in t.cases('density_plancheck',jobs,render):
        z=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            for (a,k,i),doc in zip(x['labels'],part['plans'],strict=True):
                u=l.e.d.s.h.s.measure(doc,a,1)
                if i>=0:z[v,k].append(u)
        for k in range(1,9):
            b=z['base',k][0]
            assert all((u['path'],u['cost'],u['b'],u['n'])==(b['path'],b['cost'],b['b'],1)for v in NAMES for u in z[v,k])
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for t,x,z in cases():print(t,z['base',1][0]['path'],[sum(median(u['us']for u in z[v,k])for k in range(1,9))for v in NAMES])
