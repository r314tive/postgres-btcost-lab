"""Independent libpq protocol with each binary once in each mirrored order."""
import random,sys,inspect
from collections import Counter,defaultdict
from statistics import median
if __package__:from . import jointleaf_plan as p,quota_protocol as pr
else:import jointleaf_plan as p,quota_protocol as pr
t=p.t
w=pr.w
NAMES=p.NAMES
MODES=pr.MODES
def params(q,vs=NAMES,runs=9,salt='wire6'):
    order=vs.copy();random.Random(q['tag']+salt).shuffle(order)
    return dict(q,client=pr.CLIENT[str(q['block'])],order=order+order[::-1],runs=runs)
def jobs():
    for tag,q in p.stream():yield tag,params(q)
def render(q):
    _,probe,labels=pr.render(q)
    return p.fixture(q),p.keys(q,probe),labels
def verify(script,jobs,render,names=NAMES):
    for tag,x in t.cases(script,jobs,render):
        z=defaultdict(list);cnt=Counter()
        assert 'LOAD' not in x['probe']and 'lab.path'not in x['probe']
        order=x['params']['order'];n=len(names)
        assert sorted(order[:n])==sorted(names)and order==order[::-1]
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if not k:
                    assert u['C']+u['G']==8 and (u['C']==8 if mode=='force_custom_plan'else u['G']==8 if mode=='force_generic_plan'else u['C']>=5)
                    if i>=0:cnt[part['v'],mode,u['G']]+=1
                else:
                    assert u['n']==1 and u['ns']>0
                    if i>=0:z[part['v'],mode,int(b>=n),i].append(dict(k=k,pe=u['ns']/1000))
        assert len(z)==n*3*2*x['params']['runs'] and all(len(rr)==8 for rr in z.values())
        for base,fast in p.GROUPS:
            if base not in names or fast not in names:continue
            for key in range(9):assert cnt[base,'auto',key]==cnt[fast,'auto',key]
        yield tag,x,z,cnt
def cases():yield from verify('jointleaf_wire',jobs,render)
def table(xs,mode='auto',order=None,names=NAMES,without=0):
    out={}
    for tag,x,z,c in xs:
        out[tag]={v:median(sum(u['pe']for u in z[v,mode,r,i])for r in ([order]if order is not None else (0,1))for i in range(without,x['params']['runs'])) for v in names}
    return out
def compare(data,base,other):
    a=sum(d[base]for d in data.values());b=sum(d[other]for d in data.values())
    ratios=[(d[other]/d[base],tag)for tag,d in data.items()]
    return round(a,1),round(b,1),round(100*(1-b/a),2),sum(x<1 for x,t in ratios),max(ratios),min(ratios)
def report(xs,names=NAMES):
    for mode in MODES:
        for b in (0,1,None):
            prices=table(xs,mode,b,names)
            print(mode,b,[round(sum(d[v]for d in prices.values()),1)for v in names])
    for v in names:
        if v!='btleafline':print(v,compare(table(xs,names=names),'btleafline',v))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
