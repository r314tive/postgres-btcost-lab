"""A small visible alternative can hide an arbitrarily large physical stream.
Delete inside the same transaction before probing. All three live multisets coincide."""
import sys
from statistics import median
from collections import defaultdict
if __package__:from . import tail_eval as v
else:import tail_eval as v
t=v.t
h=v.h
s=v.s
NAMES=v.NAMES
ARMS=['auto','a','i','packed','scaled','keep','work']
SEQ={'warm_before':'TTTTT'}
def groups(q):
    if not q['tag'].startswith('hidden'):return v.groups(q)
    return {'T':(512,q['hidden']+1,1)}
s.groups=groups
def jobs():
    for b in (8,32):
        for hidden in (0,4096,32768):
            tag=f'hidden-b{b}-d{hidden}'
            q=dict(tag=tag,block=b,k=3,width=112,initial=9213,hidden=hidden,n=9213+512+hidden,
                   rows=9213+512+hidden,pattern='cluster',suite='hidden')
            yield tag,dict(s.c.params(q,SEQ,7,ARMS),hook=v.PLUGIN[str(b)])
def delete(q):
    a,id=s.bind(q,1).rsplit(',',1)
    return f"DELETE FROM t WHERE id={id} AND a<>{a};"
def inject(q,probe):
    tag="SET LOCAL work_mem='16384kB';"
    assert probe.count(tag)==1
    return probe.replace(tag,tag+'\n'+delete(q))
def render(q):
    setup,probe,labels=v.render(q)
    return setup,inject(q,probe),labels
def cases():
    for tag,x in t.cases('tail_hidden',jobs,render):
        q=x['params'];z=defaultdict(list)
        for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            p=doc['Plan']
            assert n==p['Actual Rows']==1 and p['Actual Loops']==1
            if a!='auto':assert doc['Origin']=='G'and doc['Built']==1
            if a in ('work','keep'):
                assert p['Before']==1 and p['Selected']==2 and p['Finished']==p['Retained']==p['Second TIDs']==1
            if a=='scaled':assert p['Second TIDs']==min(17,1+q['hidden'])
            z[name,a,i].append(dict(k=k,n=n,b=s.m.s.c.B(p),bp=p.get('Probe blocks',0),
                        pe=round(1000*(doc['Planning Time']+doc['Execution Time']))))
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        print(tag,[(a,h.price([z['warm_before',a,i]for i in range(7)]),
                       median(u['b'] for (k,arm,i),rr in z.items()if arm==a for u in rr),
                       median(u['bp'] for (k,arm,i),rr in z.items()if arm==a for u in rr))for a in ARMS])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
