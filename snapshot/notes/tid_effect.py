"""Grouped sensitivity and opportunity costs. No fitting to this panel."""
from statistics import median
from collections import defaultdict,Counter
import random,sys
if __package__:from . import tid_plan as p,tid_ndv as n
else:import tid_plan as p,tid_ndv as n
c=p.c
def summarize(data,rows,a,b):
    # Keep both block sizes, related layouts, and both treatment arms together.
    grp=defaultdict(list)
    for t,x,*_ in rows:
        d=data[t]
        grp[x['params']['group']].append((d[a],d[b]))
    vals=[(sum(u for u,v in pairs),sum(v for u,v in pairs)) for pairs in grp.values()]
    def gain(xs):return 100*(1-sum(v for u,v in xs)/sum(u for u,v in xs))
    rng=random.Random(8227)
    samples=sorted(gain(rng.choices(vals,k=len(vals)))for _ in range(10000))
    loo=[gain(vals[:j]+vals[j+1:]) for j in range(len(vals))]
    stops=[gain(vals),samples[249],samples[9749],min(loo),max(loo)]
    ratios=[(v[b]/v[a],t)for t,v in data.items()]
    return [round(u,2)for u in stops], sum(r<1 for r,t in ratios), max(ratios)
def collect(rows,phase=None):
    if phase:arms=n.ARMS;data=n.table(rows,phase)
    else:arms=c.ARMS;data=c.table(rows)
    out={}
    for tag,x,z,paths,f,raw in rows:
        q=x['params']
        for k in range(1,9):
            pv={a:paths[phase,a,k]if phase else paths[a,k] for a in arms}
            def ref(path):
                return f[phase,'off',path,k] if phase else f['off',k,path]
            times={a:median(v['us']for v in ref(a))for a in q['arms'][1:]}
            blocks={a:ref(a)[0]['b']for a in q['arms'][1:]}
            for a,u in pv.items():
                act=u['path']
                assert u['b']==blocks[act]
                out[tag,k,a]=dict(path=act,b=u['b'],us=times[act],pb=u['plan_b'],
                                  regret=times[act]/min(times.values()),br=u['b']/min(blocks.values()),
                                  opt=min(times.values()),minb=min(blocks.values()))
    print('panel',phase or 'tid',len(rows),'best',*(sum(out[t,k,'off'][v]for t in data for k in range(1,9)) for v in ('opt','minb')))
    for a in arms:
        vals=[(t,k,r)for (t,k,arm),r in out.items()if arm==a]
        assert len(vals)==8*len(rows)
        print(a,round(sum(v[a]for v in data.values()),2),*(int(sum(r[v]for t,k,r in vals))for v in ('us','b','pb')),
              max((round(r['regret'],3),t,k)for t,k,r in vals),round(max(r['br']for t,k,r in vals),3))
    pairs=[('unit','off'),('unit','prior'),('unit','tid'),('tid','prior'),('read','tid')]if not phase else [('prior','fit'),('prior','flat'),('prior','scale'),('prior','retain'),('off','fit'),('unit','fit')]
    for a,b in pairs:
        changed=[(t,k,out[t,k,a]['path'],out[t,k,b]['path'],out[t,k,b]['us']-out[t,k,a]['us'])for t in data for k in range(1,9)if out[t,k,a]['path']!=out[t,k,b]['path']]
        print(a,b,summarize(data,rows,a,b),len(changed),Counter((r[2],r[3])for r in changed))
        if '--detail'in sys.argv:print(sorted(changed,key=lambda t:-abs(t[-1]))[:5])
    return out
def main():
    xs=c.fresh(list(c.cases()));plans={tag:z for tag,x,z,*_ in p.cases()}
    combined=[(tag,x,z,paths,plans[tag],raw)for tag,x,z,paths,occ,raw in xs]
    collect(combined)
    xs=list(n.cases())
    first,last=[collect(xs,phase) for phase in n.PHASES]
    for a in n.ARMS:
        diff=[(t,k,first[t,k,a]['path'],last[t,k,a]['path'])for t,k,arm in first if arm==a and first[t,k,a]['path']!=last[t,k,a]['path']]
        print('refresh',a,len(diff),Counter((r[2],r[3])for r in diff))
if __name__=='__main__':main()
