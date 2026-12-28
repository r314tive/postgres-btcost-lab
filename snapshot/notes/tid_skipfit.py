"""Warm skip-scan replay, no extra root read. Python 3 standard library."""
from collections import Counter,defaultdict
from dataclasses import dataclass
from math import ceil,sqrt
from pathlib import Path
from statistics import median
import gzip,json

ROOT=Path(__file__).resolve().parents[1]/'evidence'

@dataclass
class Row:
    stage:str
    tag:str
    block:int
    k:int
    N:int
    K:int
    trueK:int
    pages:int
    A:float
    U:float
    I:float
    seq:float
    ta:int
    ti:int
    best:int


def archive(stage):
    for path in sorted(ROOT.glob(stage+'-*.json.gz')):
        with gzip.open(path)as f:
            x=json.load(f)
        q=x['params']
        if q.get('panel')=='witness' or q['stage']=='witness':
            continue
        rel={v['relname']:v for v in x['physical']}
        N=q['n']
        T=rel['t']['relpages']
        pages=rel['t_by_id']['relpages']
        K=next(u['n_distinct'] for u in x['stats']if u['attname']=='tenant_id')
        K=round(-K*N if K<0 else K)
        assert rel['t_by_id']['reltuples']==N
        v='bttid' if stage=='tid_plan' else 'btstride'
        part=next(p for p in x['parts']if p['v']==v)
        z={};ts=defaultdict(list);native={}
        for l,d in zip(x['labels'],part['plans'],strict=True):
            if stage=='tid_plan':
                mode,a,k,i=l
                if a=='native' and mode in ('prior','unit') and i==0:
                    native[mode,k]=d['Plan']['Index Name']
                if mode!='off' or i<0:continue
            else:
                a,k,i,*diag=l
                if i<0 or any(diag):continue
            z[k,a]=d['Plan']
            ts[k,a].append(round(1000*d['Execution Time']))
        for k,m in enumerate(q['sizes'],1):
            a,i,b,s=[z[k,j] for j in ('a','i','ba','seq')]
            r=b['Plans'][0]
            J=r['Total Cost']
            f=1.01 if a['Startup Cost']>1.01*i['Startup Cost'] else 1
            P=min(T,ceil(2*T*m/(2*T+m)))
            A=(J+.6375*m+P)*f
            U=min(a['Total Cost'],J+1.0125*m)*f
            row=Row(stage,q['tag'],q['block'],k,N,K,q['actual'],pages,A,U,
                      i['Total Cost'],s['Total Cost'],median(ts[k,'a']),median(ts[k,'i']),
                      min(median(ts[k,j]) for j in q['arms'][1:]))
            if native:
                for mode,cut in [('prior',A),('unit',U)]:
                    assert native[mode,k]==('t_a'if cut<row.I else 't_by_id')
            assert all(len(ts[k,j])==q['reps'] for j in q['arms'][1:])
            assert max(row.I,price(row),price(row,true=True))*1.01<row.seq
            assert row.I<=z[k,'bi']['Total Cost']<min(z[k,arm]['Total Cost'] for arm in ('ai','ia'))
            yield row


def data():
    return [r for s in ('stride_train','heap_plan','tid_plan')for r in archive(s)]

def score(rows,func,arm='A'):
    y=[]
    for r in rows:
        a=getattr(r,arm)<func(r)
        y.append((r.ta if a else r.ti,min(r.ta,r.ti),r.best))
    return sum(t for t,u,v in y),round(max(t/u for t,u,v in y),3),sum(t!=u for t,u,v in y)

def price(r,p=2,n=.00625,k=.25,w=32,true=False):
    K=r.trueK if true else r.K
    return 4.0125+p*r.pages+n*r.N+k*min(K,r.N/w)

def partitions(R,keys):
    g=defaultdict(list)
    for r in R:g[keys(r)].append(r)
    return g


def bound(R,key,arm='A'):
    groups=partitions(R,lambda r:(r.block,r.N,r.pages,key(r)))
    total=0;worst=(0,)
    for name,g in groups.items():
        limit=min(r.seq for r in g)/1.01
        cuts=[4]+sorted({getattr(r,arm)for r in g if 4<getattr(r,arm)<limit})+[limit]
        scores=[score(g,lambda r:(left+right)/2,arm)for left,right in zip(cuts,cuts[1:])]
        total+=min(scores)[0]
        worst=max(worst,(min(item[1] for item in scores),name))
    return len(groups),total,worst


def sensitivity(R):
    for key in [lambda r:1,lambda r:min(r.K,r.N/32),lambda r:r.K,lambda r:r.trueK]:
        print('bounds',bound(R,key),bound(R,key,'U'))
    changes=[]
    for r in R:
        if (r.A<price(r))!=(r.A<r.I):
            changes.append((r.tag,r.k,(r.ti-r.ta)*((r.A<price(r))-(r.A<r.I))))
    print('changes',len(changes),Counter((v>0)-(v<0)for _,_,v in changes))
    print('nearest',min((abs(r.A-price(r)),r.tag,r.k,r.A,price(r))for r in R))
    for stage in ('stride_train','heap_plan','tid_plan'):
        scores=[r for r in R if r.stage==stage]
        for b in (8,32):
            d=[r for r in scores if r.block==b]
            print(stage,b,round(sum((r.ti-r.ta)*((r.A<price(r))-(r.A<r.I))for r in d)))

def kaxis(rows):
    # Optimize k in a fixed family. Tie at threshold prefers I.
    cuts=sorted({0.0,0.5}|{(r.A-price(r,k=0))/min(r.K,r.N/32) for r in rows})
    lo,hi=0.0,0.5
    best=float('inf')
    for l,h in zip(cuts,cuts[1:]):
        if l<0 or h>.5:continue
        loss=score(rows,lambda r:price(r,k=(l+h)/2))[0]
        if loss<best:
            best,lo,hi=loss,l,h
        elif loss==best and l==hi:
            hi=h
    assert 0<lo<hi<.5
    return best,lo,hi


def main():
    rows=data()
    assert len(rows)==576 and len({r.tag for r in rows})==72
    print('stale K',sum(r.K!=r.trueK for r in rows))
    for stage in ('stride_train','heap_plan','tid_plan',None):
        g=[r for r in rows if stage is None or r.stage==stage]
        print('series',stage,'A/I oracle',sum(min(r.ta,r.ti)for r in g),
              'seven paths',sum(r.best for r in g))
        for mode in ('A','U'):
            print(mode,[score(g,f,mode) for f in (lambda r:r.I,price,
                  lambda r:price(r,true=True),lambda r:price(r,n=.0140625,k=0))])
        fit=kaxis(g)
        print('k interval',fit)
        if stage:
            train=[r for r in rows if r.stage!=stage]
            _,l,h=kaxis(train)
            print('other two fit and loss here',(l,h),score(g,lambda r:price(r,k=(l+h)/2)))
    sensitivity(rows)
    invisible=0
    known=[r for r in rows if r.stage=='stride_train']
    for key,g in partitions(known,lambda r:(r.block,r.N,r.pages,r.K,r.A)).items():
        regret=min(sum(r.ta for r in g),sum(r.ti for r in g))-sum(min(r.ta,r.ti)for r in g)
        if regret:
            print('alias',key,regret,[(r.tag,r.k,r.ta,r.ti)for r in g])
            invisible+=regret
    assert invisible==27
    assert bound(rows,lambda r:r.K)[1]-bound(rows,lambda r:r.trueK)[1]==invisible
    ablated=lambda r:price(r,n=.0140625,k=0)
    print('K-specific changes',sum((r.A<price(r))!=(r.A<ablated(r))for r in rows))
    for b in (8,32):
        for g in (4,24,48,96,160,256):
            sample=[r for r in rows if r.tag==f'stride-b{b}-g{g}']
            print(b,g,sample[0].K,sample[0].trueK,median(r.ti for r in sample))
        for tag in ('grid','tail'):
            g=[r for r in rows if r.tag.startswith('tid-'+tag) and r.block==b]
            print(b,tag,len(g),g[0].pages,g[0].K,median(r.ti for r in g),price(g[0]))
    for alpha in (.95,1,1.05):
        print('AM multiplier',alpha,score(rows,lambda r:4.0125+alpha*(price(r)-4.0125)))
    for n in (16,24,32,48,64):
        print('pivot',n,score(rows,lambda r:price(r,k=n/128,w=n)))
    for arm in ('A','U'):
        print('worst',arm,max(((r.ta if getattr(r,arm)<price(r)else r.ti)/min(r.ta,r.ti),
              r.tag,r.k,r.ta,r.ti)for r in rows))
    assert score(rows,price)==(28628,2.384,48)
    assert score(rows,lambda r:r.I)==(28905,2.384,57)


if __name__=='__main__':
    main()
