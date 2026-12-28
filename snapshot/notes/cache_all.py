"""Same generic risk for the same filtered heap candidates with and without a B-tree bound."""
import sys
from collections import defaultdict,Counter
from fractions import Fraction
if __package__:
    from . import cache_risk as r
else:
    import cache_risk as r
t,c=r.t,r.c
NAMES=['base','mixfast','riskpage','riskall']
MORE=((8,18800,1240,94,320,10,4,.765),(32,20480,3020,256,1000,80,4,.255),
      (8,25800,3140,430,48,30,1.1,.944),(32,15200,160,20,48,10,1.1,.135),
      (8,15400,1990,110,48,80,4,.485),(32,17600,2300,160,320,30,4,.692))
def jobs():
    for tag,p in r.jobs():
        yield tag,dict(p,order=[('riskall' if v=='rowprice' else v) for v in p['order']])
    for j,(b,n,d,k,w,h,rpc,seed) in enumerate(MORE,21):
        peak=n*h//100
        assert peak%k==0
        cfg=dict(family='skew',n=n,distinct=d,tenants=k,width=w,seed=seed,mode='generic',rpc=rpc,
                 profile='skew',p_peak=h/100,peak_rows=peak,common=peak,rare=1)
        tag=f's{j:02d}-b{b}-w{w}-d{d:04d}-p{h}-skew-g'
        i=j%4
        yield tag,dict(tag=tag,block=b,setting=cfg,order=NAMES[i:]+NAMES[:i],rotation=c.FIXTURES[(j-1)%4])
def cases():
    for tag,x in t.cases('cache_all',jobs,r.render):
        groups=defaultdict(list)
        for rec in r.measure(x):groups[rec['v'],rec['mode'],rec['start']].append(rec)
        for v in NAMES:
            for start in r.STARTS:
                cust,gen=groups[v,c.MODES[1],start],groups[v,c.MODES[2],start]
                auto=groups[v,c.MODES[0],start]
                assert len(cust)==len(gen)==len(auto)==25
                assert [(q['cost'],q['path'],q['b']) for q in cust]==[(q['cost'],q['path'],q['b']) for q in groups['base',c.MODES[1],start]]
                for (pred,margin),actual in zip(r.row.rule.replay(cust,gen),auto):
                    assert (pred['chosen'],pred['b'])==(actual['chosen'],actual['b']),(tag,v,start,pred,actual,margin)
        yield tag,x,groups
def audit():
    xs=list(cases())
    for lo,hi in ((1,20),(21,26)):
        for mode in c.MODES:
            for v in NAMES:
                obs=[]
                for tag,x,g in xs:
                    if not lo<=int(tag[1:3])<=hi:continue
                    for start in r.STARTS:
                        ys=g[v,mode,start]
                        b=sum(q['b'] for q in ys)
                        old=sum(q['b'] for q in g['base',mode,start])
                        obs.append((b,old,tag[:3],start,ys[-1]['generic']))
                print(lo,mode,v,sum(o[0] for o in obs),sum(o[-1] for o in obs),
                      'better/same/worse',[sum((b>old)-(b<old)==i for b,old,*_ in obs) for i in (-1,0,1)],
                      'max vs base',max((Fraction(b,old),tag,start,b,old) for b,old,tag,start,n in obs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,r.render)
    else:audit()
