"""A separate term for TID-ordered B-tree equality, conditional on warm heap.
Calibration uses 12 previously measured stride_train loads (no tuning on later pairs).
"""
from statistics import median
from math import sqrt,ceil
if __package__:from . import stride_train as tr,stride_test as tst
else:import stride_train as tr,stride_test as tst

def ml(T,n):
    p=min(ceil(2.*T*n/(2*T+n)),T)
    return p*(4.-3.*sqrt(p/T)) if p>1 else 4.*p

def rows(xs,b=None):
    for tag,x,z in xs:
        q=x['params']
        if b and q['block']!=b:continue
        rel=x['physical'][0];T=rel['relpages']
        assert rel['relname']=='t' and rel['reltuples']==q['n']
        ctrl=next(r for r in x['parts']if r['v']=='btstride')
        raw={}
        for label,doc in zip(x['labels'],ctrl['plans'],strict=True):
            if label[0]=='ba'and label[2]==0 and not label[3:4]==[1]:raw[label[1]]=doc['Plan']
        for k,n in enumerate(q['sizes'],1):
            t=raw[k]['Plans'][0]['Total Cost']
            assert raw[k]['Plans'][0]['Plan Rows']==n
            est={arm:z['btstride',k,arm][0]['cost'] for arm in q['arms'][1:]}
            cpu={arm:median(u['us']for u in z['btstride',k,arm])for arm in est}
            n0=t+.0125*n
            assert abs(t+.015*n+.00025+ml(T,n)-est['ba'])<.0101
            yield tag,k,n,est,cpu,n0,ml(T,n)

def best_other(est):
    return min((a for a in est if a not in ('a','ba')),key=est.get)
def action(row,beta):
    _,_,n,est,cpu,n0,h=row
    if beta=='base':return min(est,key=est.get)
    c=est.copy()
    if beta=='order':c['a']=min(c['a'],n0+h)
    else:
        c['a']=min(c['a'],n0+beta*n)
        c['ba']=max(c['ba'],n0+.00025+.0025*n+beta*n)
    return min(c,key=c.get)

def score(rows,beta):
    y=[(u[4][action(u,beta)],min(u[4].values()),u[0],u[1]) for u in rows]
    return sum(a for a,_,_,_ in y),round(max(a/b for a,b,*_ in y),3),sum(a==b for a,b,*_ in y)

def sweep(rows):
    # The floor implies C_A < C_BA. A is fixed if g is large enough,
    # otherwise A wins for beta < (g - n0)/n where g is the next cheapest.
    cuts={0.,4.}
    for _,_,n,est,cpu,n0,h in rows:
        other=est[best_other(est)]
        if est['a']>other and 0<(other-n0)/n<4:cuts.add((other-n0)/n)
    cuts=sorted(cuts)
    scores=[(score(rows,(x+y)/2),x,y)for x,y in zip(cuts,cuts[1:])]
    best=min(t[0][0]for t in scores)
    intervals=[]
    for (loss,*_),x,y in scores:
        if loss!=best:continue
        if intervals and intervals[-1][1]==x:intervals[-1]=(intervals[-1][0],y)
        else:intervals.append((x,y))
    lo,hi=max(intervals,key=lambda t:t[1]-t[0])
    value=sqrt(lo*hi)if lo else hi/2
    return best,intervals,value
def report(xs,other):
    for b in (8,32,None):
        data=list(rows(xs,b))
        opt=sweep(data)
        print(b,len(data),'minimum',opt,'base',score(data,'base'),'order',score(data,'order'),'new',score(data,opt[2]))
        print('drop table',sorted(set(round(sweep([u for u in data if u[0]!=t])[2],4)for t in set(row[0]for row in data))))
        val=list(rows(other,b))
        print('existing stress (not fresh)',[(b,score(val,b))for b in ['base','order',opt[2]]])
if __name__=='__main__':report(list(tr.cases()),list(tst.cases()))
