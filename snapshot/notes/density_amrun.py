"""Force the same ordinary index path in each build. Compare the AM implementations."""
import sys,random
from statistics import median
from collections import defaultdict
if __package__:from . import density_eval as e,density_am as am
else:import density_eval as e,density_am as am
d=e.d
t=e.t
NAMES=['base']+am.NAMES
def jobs():
    for tag,q in e.stream():
        if q['stage']=='challenge' or q['stage']=='twin':continue
        order=NAMES.copy();random.Random(tag+'am').shuffle(order)
        yield tag,dict(q,order=order,reps=9,arms=['i'])
    for tag,q in e.twin.jobs0():
        order=NAMES.copy();random.Random(tag+'am').shuffle(order)
        yield tag,dict(q,order=order,reps=9,arms=['i'])
def render(q):return e.fixture(q),*e.p.batch(q)
def cases():
    for tag,x in t.cases('density_amrun',jobs,render):
        z=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i),doc in zip(x['labels'],part['plans'],strict=True):
                u=d.s.h.s.measure(doc,arm,1)
                if i>=0:z[v,k].append(u)
        for j in range(1,9):
            b=z['base',j][0]
            for v in NAMES:
                rr=z[v,j]
                assert len(rr)==9 and all(u['cost']==b['cost']and u['path']==b['path'] for u in rr)
                assert len(set((u['search'],u['b'])for u in rr))==1
                if v=='btleafline':assert all(u['b']==b['b']and u['search']==b['search']for u in rr)
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        print(tag,[(z[v,2][0]['b'],z[v,2][0]['search'],median(u['us']for k in range(1,9)for u in z[v,k]))for v in NAMES])
    for v in NAMES:
        pp=lambda z,n:sum(median(u['us']for u in z[n,k])for k in range(1,9))
        print(v,sum(pp(z,v)for _,_,z in xs),max((round(pp(z,v)/pp(z,'base'),3),t)for t,_,z in xs))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
