"""Separate cost calibration, search transitions and unknown page occupancy."""
from collections import Counter
from statistics import median
if __package__:from . import first_plan as f,first_model as m
else:import first_plan as f,first_model as m

def route(pivots,z,fourth):
    mode,g='seek',None
    linear=[]
    S=V=0
    for j,(u,y)in enumerate(pivots):
        seek=mode=='seek'
        left=m.before((u,y),g,z,seek)
        if seek and left:continue
        V+=1
        if mode=='check' and left:
            mode='seek'
            continue
        S+=seek
        if not seek:linear.append(j)
        g=u+int(y is not None and y>z)
        if y==z:mode='open'
        elif not seek or y is None or (j==0 and fourth):mode='check'
        else:mode='seek'
    return linear,S+int(mode=='seek'),V+1

def price(route,q,n,fast=False):
    pages,S,V=route
    alpha,beta=(2.,.015)if q['block']==8 else(.9,.005)
    return alpha*S+.25*(V-S)+beta*len(pages)*(q['n']/n)/(10 if fast else 1)+4.0125

def measure(x,z,k):
    q=x['params'];aux=x['aux']
    want=f.s.r.p.ID+43*(q['offsets'][k-1]+k)
    first=aux['firstleaf']
    pivots=[(u,y or None)for u,y,*_ in aux['leaves'][1:]]
    sizes=[v[4]for v in aux['leaves']]
    count=None
    if pivots[0][1] not in (None,want):count=m.first_count(first,pivots[0],want)
    root=route(pivots,want,False);alt=route(pivots,want,True)
    obs=m.predict(pivots,first,want,sizes)
    fixed=root if count is None or count<=3 else alt
    forecast=(sum(sizes[j]for j in fixed[0]),*fixed[1:])
    if obs is not None:assert obs==forecast
    u=z['btmeter',k,'i'][0]
    actual=(u['forced2'],u['search'],u['pages'])
    assert u['b']==actual[1]+actual[2]+1
    gap=max(b[0]-a[0]for a,b in zip(pivots,pivots[1:]))
    projected=[price(root,q,len(sizes)),price(fixed,q,len(sizes)),max(price(root,q,len(sizes)),price(alt,q,len(sizes))),
               price(root,q,len(sizes),True),price(fixed,q,len(sizes),True)]
    plans=[z[v,k,'i'][0]['cost'] for v in f.BINS]
    for v,a,b in zip(f.BINS[1:],projected,plans[1:],strict=True):
        if gap>1:assert b==plans[0],(v,q['tag'],k,gap,b,plans)
        else:assert abs(a-b)<.0051,(v,q['tag'],k,gap,a,b,plans)
    return dict(tag=q['tag'],k=k,gap=gap,actual=actual,pred=forecast,advanced=obs,count=count,
        read=(gap<=1 and price(root,q,len(sizes))!=price(alt,q,len(sizes))),
        estimated=len(fixed[0])*q['n']/len(sizes),pages=fixed[0],plans=plans)

def check(xs):
    rows=[measure(x,z,k)for _,x,z in xs for k in range(1,9)]
    valid=[r for r in rows if r['advanced']is not None]
    accepted=[r for r in rows if r['gap']<=1]
    print('points, max gaps, advances, leaf reads, accepted, theoretical, exact, avg fill exact, worst residual',len(rows),
       Counter(r['gap']for r in rows),Counter(r['count']for r in rows),sum(r['read']for r in rows),
       len(accepted),len(valid),sum(r['actual']==r['pred']for r in valid),
       sum(abs(r['estimated']-r['actual'][0])<.001 for r in accepted),round(max((abs(r['estimated']-r['actual'][0])for r in accepted),default=0),2))
    for r in valid:
        if r['actual']!=r['pred']:print('miss',r['tag'],r['k'],r['pred'],r['actual'])
    for v in f.BINS:
        cost=[];excess=[];prep=[];B=[];choose=Counter()
        for tag,x,z in xs:
            for k in range(1,9):
                rr=z[v,k,'native']
                arm=rr[0]['path']
                choose[arm]+=1
                cost.append(median(u['us']for u in rr))
                prep.append(median(u['prep']for u in rr))
                B.append(median(u['plan_b']for u in rr))
                alts={a:median(u['us']for u in z[v,k,a])for a in x['params']['arms']if a!='native'}
                excess.append((alts[arm]/min(alts.values()),tag,k,arm))
        print(v,dict(choose),'execution, planning, buffers, worst',sum(cost),sum(prep),sum(B),max(excess))
    return rows
if __name__=='__main__':
    xs=list(f.cases())
    for stage in ['hidden','sparse','first_unseen']:
        print(stage)
        check([r for r in xs if r[1]['params']['stage']==stage])
