"""One record per complete statement episode, followed by aggregates.
The extra column orders attempts from metadata only, via budget_forecast.
"""
from collections import defaultdict, Counter
from statistics import median
import budget_calls as wire,budget_paths as p,budget_forecast as model
K=list(p.ARMS)+['rule']
def price(rows):
    return [sum(r['b']for r in rows),sum(r['pb']for r in rows),
            sum(r['before']for r in rows),sum(r['tid']for r in rows),
            sum(r['p']for r in rows),sum(r['ms']for r in rows)]
def raw(plans,calls):
    for (tag,x,d),(key,y,z,cc) in zip(plans,calls,strict=True):
        assert tag==key and x['setup']==y['setup']and x['stats']==y['stats']
        def shape(o):return [{k:v for k,v in it.items()if k!='relfilenode'}for it in o['physical']]
        assert shape(x)==shape(y)
        q=x['params'];forecast=model.forecast(x)
        rule='q'+str(forecast['threshold'])
        for v in p.NAMES:
            for mode in p.MODES:
                for arm in K:
                    k=rule if arm=='rule'else arm
                    rows=d[v,mode,k,0]
                    assert [r['G']for r in rows]==[r['G']for r in d[v,mode,k,-1]]
                    assert cc[v,mode,k]==[rows[-1]['G']]*(2*(1+y['params']['runs']))
                    u=price(rows)
                    keys=sorted(set(r['key']for r in rows))
                    ns=[[sum(sum(z[v,mode,k,kk,h,rep])for kk in keys)for rep in range(y['params']['runs'])]for h in (0,1)]
                    yield dict(plate=q['plate'],tag=tag,block=q['block'],v=v,mode=mode,arm=arm,
                         pick=k,tenant=q['tenants'],G=rows[-1]['G'],B=u[0],P=u[1],L=u[2],TID=u[3],
                         planning=u[4],exe=u[5],us=median(ns[0]+ns[1]),us0=median(ns[0]),us1=median(ns[1]))
def matrix(rows,plate,v,mode,metric):
    mm=defaultdict(dict)
    for r in rows:
        if r['plate']==plate and r['v']==v and r['mode']==mode:
            mm[r['tag']][r['arm']]=r[metric]
    assert all(list(a)==K for a in mm.values())
    return mm
def summary(mm):
    data={}
    for k in K:
        regret,t=max((row[k]/min(row.values()),t)for t,row in mm.items())
        delta,u=max((row[k]/row['native'],t)for t,row in mm.items())
        data[k]=dict(total=sum(row[k]for row in mm.values()),regret=regret,witness=t,delta=delta,loss=u,
                     improve=sum(row[k]<row['native']for row in mm.values()),
                     rank=sum(row[k]==min(row.values())for row in mm.values()))
    return data
def results():
    return list(raw(p.cases(),wire.cases()))
def report(rows):
    print(K)
    for plate in ('alias','budget'):
        for v in p.NAMES:
            for mode in p.MODES:
                for measure in ('B','us'):
                    data=summary(matrix(rows,plate,v,mode,measure))
                    print(plate,v,mode,measure,[round(r['total'],1)for r in data.values()],'R',
                         [round(r['regret'],2)for r in data.values()])
if __name__=='__main__':report(results())
