"""Client-side validation, one independent paired series on each of 20 new tables."""
import sys,random,inspect
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import density_eval as e,quota_protocol as pr
else:import density_eval as e,quota_protocol as pr
t=e.t
w=pr.w
NAMES=['base','btdenseprice']
MODES=pr.MODES
def jobs():
    for tag,q in e.holdout():
        order=NAMES.copy();random.Random(q['tag']+'clock').shuffle(order)
        yield tag,dict(q,client=pr.CLIENT[str(q['block'])],order=order+order[::-1],runs=7)
def render(q):
    # Generate the same sequence of commands as in quota_protocol.
    _,probe,labels=pr.render(dict(q,layout='fan')if q['layout']=='spaced'else q)
    return e.fixture(q),probe,labels
def verify(script,jobs,render):
    for tag,x in t.cases(script,jobs,render):
        z=defaultdict(list);cnt=Counter()
        assert 'LOAD' not in x['probe'] and 'lab.path' not in x['probe']
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if not k:
                    assert u['C']+u['G']==8 and (u['C']==8 if mode=='force_custom_plan'else u['G']==8 if mode=='force_generic_plan'else u['C']>=5)
                    if i>=0:cnt[part['v'],mode,u['G']]+=1
                else:
                    assert u['n']==1 and u['ns']>0
                    if i>=0:z[part['v'],mode,0 if b<=1 else 1,i].append(dict(k=k,pe=u['ns']/1000))
        assert len(z)==2*3*2*x['params']['runs'] and all(len(rr)==8 for rr in z.values())
        yield tag,x,z,cnt
def cases():yield from verify('density_wire',jobs,render)
def totals(xs,names=NAMES):
    for mode in MODES:
        for b in (0,1,True):
            a,c=([pr.h.price([z[v,mode,r,i]for r in (range(2) if b is True else [int(b)])for i in range(x['params']['runs'])])for _,x,z,_ in xs]for v in names)
            r=[(u/v,tag)for u,v,(tag,*_)in zip(c,a,xs)]
            yield mode,b,round(sum(a),1),round(sum(c),1),sum(u<1 for u,t in r),max(r),min(r)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:
        for row in totals(list(cases())):print(*row)
