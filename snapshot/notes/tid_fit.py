"""Warm TID/heap tradeoff. Only historical heap_plan data, in microseconds."""
from dataclasses import dataclass
from pathlib import Path
import gzip
import json
from statistics import median
from fractions import Fraction as F
from collections import defaultdict, Counter

ROOT=Path(__file__).resolve().parents[1]/'evidence'

@dataclass
class R:
    name:str
    k:int
    block:int
    m:int
    D:int
    J:float
    A:float
    I:float
    S:float
    f:float
    ta:int
    ti:int
    oracle:int
    group:str
    pair:str
    deltas:tuple

def archive():
    for path in sorted(ROOT.glob('heap_plan-*.json.gz')):
        with gzip.open(path) as f:
            u=json.load(f)
        q=u['params']
        if q['stage']=='witness':
            continue
        p=next(x['plans']for x in u['parts']if x['v']=='btstride')
        t=defaultdict(list)
        z={}
        single={}
        for (arm,k,i,m),doc in zip(u['labels'],p,strict=True):
            if m or i<0:continue
            t[k,arm].append(round(1000*doc['Execution Time']))
            z[k,arm]=doc['Plan']
            single[k,arm,i]=t[k,arm][-1]
        for k,m in enumerate(q['sizes'],1):
            a,i,b,s=[z[k,j] for j in ('a','i','ba','seq')]
            r=b['Plans'][0]
            assert m==r['Plan Rows']==r['Actual Rows'] and not b['Lossy Heap Blocks']
            assert a['Startup Cost']>=i['Startup Cost']
            assert i['Total Cost']*1.01<s['Total Cost']
            assert i['Total Cost']<=z[k,'bi']['Total Cost']<min(z[k,arm]['Total Cost'] for arm in ('ai','ia'))
            assert all(len(t[k,j])==5 for j in q['arms'])
            pair=q['tag'].rsplit('-',1)[0] if q['tag'].startswith('twin-') else q['tag']
            group=pair.split('-')[-1] if pair.startswith('twin-') else ('g'+str(q['per']) if q['per']<q['L'] else ('L+1' if q['per']==q['L']+1 else '2L'))
            yield R(q['tag'],k,q['block'],m,b['Exact Heap Blocks'],r['Total Cost'],
                     a['Total Cost'],i['Total Cost'],s['Total Cost'],
                     1.01 if a['Startup Cost']>1.01*i['Startup Cost'] else 1,
                     median(t[k,'a']),median(t[k,'i']),
                     min(median(t[k,j]) for j in q['arms'][1:]),group,pair,
                    tuple(single[k,'i',j]-single[k,'a',j] for j in range(5)))

def pick(r,b,d,cap=True):
    a=r.J+.0125*r.m+b*r.m+d*r.D
    return (min(r.A,a) if cap else a)*r.f<r.I

def score(data,b,d,cap=True):
    t=[r.ta if pick(r,b,d,cap)else r.ti for r in data]
    return (sum(t), round(max(z/min(r.ta,r.ti)for z,r in zip(t,data)),3),
            round(max(z/r.oracle for z,r in zip(t,data)),3),sum(z>min(r.ta,r.ti) for z,r in zip(t,data)))


SCALE=40400 # lcm(80,100,101)
def limit(r):
    return round(r.I*100)*(400 if r.f>1 else 404) - round(r.J*100)*404 - 505*r.m


def sweep(data, cap):
    """Enumerate both sides of each positive decision line in O(n^2 log n)."""
    total=sum(r.ti for r in data)
    lines=[]
    for r in data:
        if cap and r.f*r.A < r.I:
            total+=r.ta-r.ti
        elif limit(r)>0:
            lines.append((limit(r),r.m,r.D,r.ti-r.ta))
    winner=None
    # On a positive segment of an anchor line, going just below it
    # enables A on every coincident line. Their total saving is tied.
    for p,m,d,_ in lines:
        top=F(p,m)
        gain=tied=0
        events=defaultdict(int)
        for q,n,e,w in lines:
            v=q*d-p*e
            slope=n*d-m*e
            if slope==0 and v==0:
                tied+=w
                continue
            if v>0 or (v==0 and slope<0):
                gain+=w
            if slope*v>0:
                beta=F(v,slope)
                if beta<top:
                    events[beta]+=w if slope<0 else -w
        events[top]=0
        start=0
        for end in sorted(events):
            candidate=total-gain-max(0,tied)
            if winner is None or candidate<winner[0]:
                winner=(candidate,(start+end)/2,p,m,d,tied>0)
            gain+=events[end]
            start=end
    value,b,p,m,d,below=winner
    z=(p-m*b)/d
    ys=[(q-n*b)/e for q,n,e,w in lines]
    lo=max([0]+[v for v in ys if v<z]) if below else z
    hi=z if below else min([z+SCALE]+[v for v in ys if v>z])
    u=(lo+hi)/2
    assert value==sum(r.ta if (cap and r.A*r.f<r.I) or b*r.m+u*r.D<limit(r)
                      else r.ti for r in data)
    return value,float(b/SCALE),float(u/SCALE)

def ithreshold(r,b,d,cap):
    a=round(r.J*100)*404+505*r.m+round(b*SCALE)*r.m+round(d*SCALE)*r.D
    if cap:a=min(round(r.A*100)*404,a)
    return F(a*(101 if r.f>1 else 100),100*SCALE)


def identify(data,params,attr,verbose=False):
    """One free I total per stratum, only A and I, with Seq protected."""
    groups=defaultdict(list)
    for r in data:
        groups[getattr(r,attr)].append(r)
    count=exact=total=0
    for name,g in sorted(groups.items()):
        assert len({r.I for r in g})==1
        limit_i=F(round(g[0].S*100),101)
        assert len({r.S for r in g})==1
        # The startup of I is at most 0.41. All tests admit an I total >=1.
        bounds=[(ithreshold(r,*params),r) for r in g]
        lo=max([F(1)]+[v for v,r in bounds if r.ta<r.ti])
        hi=min([limit_i]+[v for v,r in bounds if r.ta>r.ti])
        count+=lo<hi
        exact+=all((r.I>float(v)) == (r.ta<r.ti) or r.ta==r.ti for v,r in bounds)
        cuts=sorted({F(1),limit_i}|{v for v,r in bounds if 1<v<limit_i})
        def cost(i):
            return sum(r.ta if i>v else r.ti for v,r in bounds)
        opt=min((cost((x+y)/2), x,y) for x,y in zip(cuts,cuts[1:]))
        total+=opt[0]
        if verbose:
            print(name,g[0].I,tuple(round(float(v),3) for v in (lo,hi)),
                  tuple(round(float(v),3) for v in opt),
                  opt[0]-sum(min(r.ta,r.ti) for r in g))
    return len(groups), count,exact,total


def axis(data,cap,attr='m'):
    cuts=sorted({F(0)}|{F(limit(r),SCALE*getattr(r,attr)) for r in data if limit(r)>0})
    def price(v):
        return sum(r.ta if (cap and r.A*r.f<r.I) or v*getattr(r,attr)*SCALE < limit(r)
                   else r.ti for r in data)
    return min((price(v),float(v),float(u))for v,u in zip(cuts,cuts[1:]+[F(1_000)]))

def family(data):
    """Project out the unknown I prices and then delta. Only strict constraints."""
    by=defaultdict(list)
    for r in data:by[r.pair].append(r)
    constraints=[]
    for group,g in by.items():
        low=[(F(1),0,0,'floor')]
        high=[(F(round(g[0].S*100),101),0,0,'seq')]
        for r in g:
            if r.ta==r.ti:continue
            f=F(round(r.f*100),100)
            line=ithreshold(r,0,0,False),f*r.m,f*r.D,(r.name,r.k)
            if (r.name=='fresh-b32-g91-k588' and r.k==6) or r.ta>r.ti:high.append(line)
            else:low.append(line)
        for a,b,c,l in low:
            for d,e,h,u in high:
                constraints.append((a-d,b-e,c-h,l,u))
    # a+b*beta+c*delta<0. We first use the open positive quadrant.
    # Check beta=0 separately using the lower and upper delta endpoints.
    above=[(F(0),F(0),('delta0',))]
    below=[]
    direct=[(F(0),F(-1),('beta0',))]
    for a,b,c,l,u in constraints:
        if not c:direct.append((a,b,(l,u)))
        else:(above if c<0 else below).append((-a/c,-b/c,(l,u)))
    for a,b,l in above:
        for c,d,u in below:
            direct.append((a-c,b-d,(l,u)))
    assert all(a<0 or b for a,b,_ in direct)
    x=max(((-a/b,l) for a,b,l in direct if b<0),key=lambda p:p[0])
    y=min(((-a/b,l) for a,b,l in direct if b>0),key=lambda p:p[0])
    print('joint beta',x,y,float(x[0]),float(y[0]))
    for beta in (F(0),F(1,4),F(5,8)):
        lo=max(((a+b*beta,l) for a,b,l in above),key=lambda p:p[0])
        hi=min(((a+b*beta,l) for a,b,l in below),key=lambda p:p[0])
        print(beta,lo,hi,float(lo[0]),float(hi[0]))

def contrast(data):
    for block in (8,32):
        pairs=defaultdict(list)
        for r in data:
            if r.block==block and r.name.startswith('twin-'):
                pairs[r.pair,r.k].append(r)
        z=[]
        groups=defaultdict(list)
        for a,b in pairs.values():
            assert a.m==b.m and a.J==b.J and a.D<b.D
            z.append((b.D-a.D,b.ta-a.ta,b.ti-a.ti))
            groups[a.name].append(a)
            groups[b.name].append(b)
        page=sum(d*u for d,u,v in z)/sum(d*d for d,u,v in z)
        placebo=sum(d*v for d,u,v in z)/sum(d*d for d,u,v in z)
        xx=xy=0
        for g in groups.values():
            avg=lambda f:sum(f(r) for r in g)/len(g)
            for r in g:
                dx=r.m-avg(lambda t:t.m)
                dy=(r.ta-page*r.D)-avg(lambda t:t.ta-page*t.D)
                xx+=dx*dx
                xy+=dx*dy
        print('time per page, per tid, ratio, I control',block,page,xy/xx,page*xx/xy,placebo)

UNIT=(1,0,True)
RULE=(5/8,1,False)


def grid(data,cap):
    # Ties in training choose the lexicographically earliest (beta,delta).
    tests=sorted({r.group for r in data})
    index={v:i for i,v in enumerate(tests)}
    rows=[(index[r.group],r.m,r.D,r.ta,r.ti,limit(r),cap and r.A*r.f<r.I)
          for r in data]
    costs={}
    for i in range(33):
        for j in range(33):
            by=[0]*len(tests)
            for k,m,d,a,t,z,fixed in rows:
                by[k]+=a if fixed or 2525*(i*m+j*d)<z else t
            costs[i/16,j/16]=sum(by),by
    best,params=min((v[0],p)for p,v in costs.items())
    print('grid',cap,best,[p for p,v in costs.items() if v[0]==best])
    loss=0
    chosen=Counter()
    for k in range(len(tests)):
        train,p=min((s-by[k],p)for p,(s,by)in costs.items())
        chosen[p]+=1
        loss+=costs[p][1][k]
    print('leave design out',loss,chosen)
    if not cap:
        assert (*params,cap)==RULE and best==11728


def report(data):
    tab=defaultdict(int)
    changed=Counter()
    for r in data:
        a=pick(r,*RULE)
        b=pick(r,*UNIT)
        gain=(r.ti-r.ta)*(a-b)
        tab[r.name]+=gain
        if a!=b:changed[('A' if a else 'I', 'win' if gain>0 else 'loss' if gain<0 else 'tie')]+=1
    print('changes relative to unit',changed,'gains',sorted(tab.items(), key=lambda p:p[1]))
    trial_gains=[sum(r.deltas[j]*(pick(r,*RULE)-pick(r,*UNIT)) for r in data) for j in range(5)]
    print('gains by trial label',trial_gains)
    for p in (RULE,UNIT):
        def ratio(r):
            return (r.ta if pick(r,*p) else r.ti)/r.oracle
        worst=max(data,key=ratio)
        print('worst',p,worst.name,worst.k,ratio(worst))
        for r in data:
            # The rounded prices and grid have an exact integer check.
            assert pick(r,*p)==(ithreshold(r,*p)<F(round(r.I*100),100))
        margin,r=min(((abs(float(ithreshold(r,*p))-r.I),r)for r in data),key=lambda t:t[0])
        print('I slack',p,margin,r.name,r.k)
    x=defaultdict(list)
    for r in data:
        if r.name.startswith('twin-'):x[r.pair,r.k].append(r)
    for p in (UNIT,RULE):
        fresh=stale=0
        for g in x.values():
            assert len(g)==2
            for r,other in (g,g[::-1]):
                fresh+=r.ta if pick(r,*p)else r.ti
                s=(r.J+.0125*r.m+p[0]*r.m+p[1]*other.D)
                stale+=r.ta if (min(s,r.A) if p[2] else s)*r.f<r.I else r.ti
        print('twins, measured and swapped D',p,fresh,stale)
        assert (fresh,stale)==((5030,5030) if p==UNIT else (4956,5252))


def main():
    data=list(archive())
    assert len(data)==224 and len({r.group for r in data})==11
    for block in (8,32,None):
        select=[r for r in data if block is None or r.block==block]
        print('block',block,'A/I oracle',sum(min(r.ta,r.ti)for r in select),
              'all',sum(r.oracle for r in select))
        for p in (UNIT,RULE,(5/8,1,True)):
            print('fixed',p,score(select,*p))
        for cap in (True,False):
            print('continuous',cap,sweep(select,cap))
    for cap in (True,False):
        grid(data,cap)
        for x in ('m','D'):
            print('axis',cap,x,axis(data,cap,x))
    assert score(data,*UNIT)[0]==12051 and score(data,*RULE)[0]==11728
    assert identify(data,(0,.3,False),'pair')[-1]==11447
    assert sweep(data,False)[0]==11714 and sweep(data,True)[0]==11746
    assert identify(data,RULE,'pair')==(22,20,10,11453)
    assert identify(data,(.25,1.5,False),'pair')[-1]==11447
    report(data)
    for p in (UNIT,RULE,(.25,1.5,False)):
        for name in ('name','pair'):
            print('free I',p,name,identify(data,p,name))
    family(data)
    contrast(data)


if __name__=='__main__':
    main()
