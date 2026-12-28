"""Exact planner discontinuity on one-cell pairs. All input page counts here
fit one internal level and the cache branch of index_pages_fetched."""
import math
from statistics import median
from collections import Counter
if __package__:from . import tid_edge as e,tid_effect as effects
else:import tid_edge as e,tid_effect as effects
def model(N,P,K,h=1):
    if K+1<=P:
        scans=min(K+1,math.ceil(.3333333*P))
        items=1
        pages=min(P,math.ceil(2*P*scans/(2*P+scans))) if scans>1 else 1
    else:
        scans=1
        items=N
        pages=P-1
    per=.0025*(math.ceil(math.log(N)/math.log(2.0))+50*(h+1))
    return scans,items,pages,4*pages+.0075*scans*items+per*scans+4.0125
def table(xs):
    groups=sorted(set(x['params']['group']for tag,x,*_ in xs))
    for group in groups:
        pair=sorted([row for row in xs if row[1]['params']['group']==group],key=lambda r:r[1]['params']['extra'])
        vals=[]
        for tag,x,z,p,f,raw in pair:
            q=x['params'];P=x['physical'][-1]['relpages'];K=q['actual'];N=q['n']
            s,m,l,est=model(N,P,K)
            for k in range(1,9):
                assert abs(f['base','off','i',k][0]['cost']-est)<.0051
                assert abs(f['base','off','bi',k][0]['cost']-est-.00275)<.0051
            vals.append((s,m,l,est))
        yield group,pair,vals
def report(xs):
    metrics=[]
    for group,pair,vals in table(xs):
        flipped={a:0 for a in e.ARMS}
        for k in range(1,9):
            def switches(v,arm):return [r[3][v,arm,k]['path']for r in pair]
            for a in e.ARMS:
                flipped[a]+=len(set(switches('bttidndv',a)))==2
            def measured(v,a):return [median(x['us']for x in r[4][v,'off',a,k])for r in pair]
            def values(v,a,key):return [r[4][v,'off',a,k][0][key]for r in pair]
            chosen=switches('base','off')
            tm={a:measured('base',a)for a in e.hp.p.p.ARM[1:]}
            ran=[tm[a][j]for j,a in enumerate(chosen)]
            best=[min(v[j]for v in tm.values())for j in range(2)]
            metrics.append((group,k,chosen,tm['a'],tm['i'],values('base','i','b'),values('base','i','search'),
                            values('base','a','cost'),ran,best,switches('bttidndv','fit')))
        print(group,[(s,m,l,round(est,2))for s,m,l,est in vals],round(vals[1][-1]/vals[0][-1],2),list(flipped.values()))
    among=[r for r in metrics if r[2][0]!=r[2][1]]
    print('flips',len(among),Counter(tuple(r[2])for r in among))
    for i,typ in [(4,'time I'),(5,'B I'),(6,'searches I')]:
        changes=[r[i][1]/r[i][0]for r in metrics]
        print(typ,'same',sum(v==1 for v in changes),'ratios',min(changes),median(changes),max(changes))
    print('largest regret',max((max(u/v for u,v in zip(r[8],r[9])),r)for r in among))
    print('largest equal I profile',max((max(u/v for u,v in zip(r[8],r[9])),r)for r in among if all(r[i][0]==r[i][1] for i in [5,6])))
    for r in among:
        if 'b32-d3'in r[0]:print('example',r)
    for v in e.NAMES:
        a=e.n.table(xs,v)
        for arm in ['prior','fit','scale']:print(v,arm,effects.summarize(a,xs,'off',arm))
    for b in [8,32,None]:
        pp=[r for r in xs if b is None or r[1]['params']['block']==b]
        for v in e.NAMES:
            for a in (['off']if v=='base'else e.ARMS):
                paths=[(x[3][v,a,k],x[4],k)for x in pp for k in range(1,9)]
                times=[median(i['us']for i in f[v,'off',u['path'],k]) for u,f,k in paths]
                print(b,v,a,sum(times),sum(u['b']for u,f,k in paths))
if __name__=='__main__':report(list(e.cases()))
