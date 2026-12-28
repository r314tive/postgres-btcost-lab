"""Price a traversal under size-biased row sampling, keeping base indexSelectivity."""
import sys
from collections import Counter,defaultdict
from fractions import Fraction
if __package__:
    from . import cachetrial as c, cache_rule as rule
else:
    import cachetrial as c, cache_rule as rule
t=c.t
NAMES=['base','mixfast','rowprice']
MORE=((8,15840,1024,144,48,10,4,.229),(32,18700,920,17,1000,10,1.1,.762),
      (8,13600,117,34,320,30,4,.591),(32,24000,2626,480,320,30,1.1,.649),
      (8,21600,3780,540,1000,80,4,.418),(32,16800,2250,14,48,80,1.1,.517),
      (8,21700,4300,217,320,10,1.1,.388),(32,13200,1520,440,48,30,4,.382))
def jobs():
    for j,(b,n,d,k,w,h,rpc,seed) in enumerate(c.f.DESIGN+MORE,1):
        peak=n*h//100
        assert peak%k==0
        cfg=dict(family='skew',n=n,distinct=d,tenants=k,width=w,seed=seed,mode='generic',rpc=rpc,
                 profile='skew',p_peak=h/100,peak_rows=peak,common=peak,rare=1)
        tag=f's{j:02d}-b{b}-w{w}-d{d:04d}-p{h}-skew-g'
        i=j%3
        yield tag,dict(tag=tag,block=b,setting=cfg,order=NAMES[i:]+NAMES[:i],rotation=c.FIXTURES[(j-1)%4])
def render(p):
    # The fixture tag determines only mode order in c.render.
    return c.render(dict(p,tag=p['rotation']))
def cases():
    for tag,x in t.cases('cache_row',jobs,render):
        groups=defaultdict(list)
        for r in c.observations(x):groups[r['v'],r['mode'],r['start']].append(r)
        for v in NAMES:
            for start in c.STARTS:
                cust,gen=groups[v,c.MODES[1],start],groups[v,c.MODES[2],start]
                auto=groups[v,c.MODES[0],start]
                assert len(cust)==len(gen)==len(auto)==21
                assert [z['b'] for z in cust]==[z['b'] for z in groups['base',c.MODES[1],start]]
                for (pred,margin),actual in zip(rule.replay(cust,gen),auto):
                    assert (pred['chosen'],pred['b'])==(actual['chosen'],actual['b']),(tag,v,start,pred,actual,margin)
        yield tag,x,c.summarize(x)
def audit():
    xs=list(cases())
    for tag,x,z in xs:
        print(tag[:3],*[tuple(sum(z[v,m,k]['B'] for k in c.STARTS) for m in c.MODES) for v in NAMES])
    for lo,hi in ((1,12),(13,20)):
        ys=[z for tag,x,z in xs if lo<=int(tag[1:3])<=hi]
        for m in c.MODES:
            for v in NAMES:
                obs=[(z[v,m,k],z['base',m,k]) for z in ys for k in c.STARTS]
                print(lo,hi,m,v,sum(q['B'] for q,b in obs),'generic',sum(q['generic'] for q,b in obs),
                      'better/same/worse',[sum((q['B']>b['B'])-(q['B']<b['B'])==s for q,b in obs) for s in (-1,0,1)])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
