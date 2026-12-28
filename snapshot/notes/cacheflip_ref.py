"""Independent, freshly prepared generic controls for the old anchors."""
import sys
from collections import defaultdict
if __package__:from . import cacheflip_anchor as a
else:import cacheflip_anchor as a
c=a.c
NAMES=c.NAMES
def jobs():
    for tag,q in a.jobs():yield tag,dict(q,order=q['order'][:len(NAMES)])
def render(q):
    sql,labels=c.generic_sql(q)
    return c.s.render(q)[0],c.hp.p.keys(q,sql),labels
def cases():
    for tag,x in c.t.cases('cacheflip_ref',jobs,render):
        z=defaultdict(list)
        for part in x['parts']:
            for (kind,arm,k,i),doc in zip(x['labels'],part['plans'],strict=True):
                u=c.hp.p.p.s.h.s.measure(doc,arm,1)
                if i>=0:z[part['v'],kind,arm,k].append(u)
        assert len(z)==len(NAMES)*5*8
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:c.t.guest(jobs,render,c.s.e.AUX)
    else:print(len(list(cases())))
