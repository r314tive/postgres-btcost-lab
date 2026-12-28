"""Seven fixed generic paths, optimizer's generic decision and two dispatchers."""
from collections import defaultdict,Counter
from statistics import median
import sys
if __package__:
    from . import reuse_hold as v
else:import reuse_hold as v
m=v.m
h=m.h
s=h.s
t=h.t
NAMES=v.NAMES
ARMS=['generic','mux2','mux7',*s.c.CTRL]
def jobs():
    for tag,q in v.jobs():
        seq={state+'_'+k:k*3 for state in ('cold','warm')for k in v.KEYS}
        yield tag,m.params(dict(q,suite='truth'),seq,5,ARMS)
def choose(a,j):
    if a in s.c.CTRL:return 'force_generic_plan',s.c.ACT.index(a)
    return m.setting(a,j)
def render(q):
    sql,probe,labels=h.batch(q,v.d.fixture(q),v.args(q),choose)
    return sql.replace('bt_aware','bt_mux'),probe.replace('bt_aware','bt_mux'),labels
def cases():
    for tag,x in t.cases('reuse_truth',jobs,render):
        z=defaultdict(list)
        for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            state=name.split('_')[0]
            assert doc['Origin']=='G' and doc['Built']==1 and doc['VersionG']==1 and doc['NG']==j+1
            plan=doc['Plan']
            if a.startswith('mux'):
                [child]=plan['Plans']
                assert plan['Node Type']=='Custom Scan' and plan['Actual Rows']==n
                u=s.measure(dict(doc,Plan=child),'native',n)
                assert u['path']==s.c.ACT[plan['Selected']]
                u['input']=(plan['A estimate'],plan['I estimate'],plan['Groups'])
            else:u=s.measure(doc,a if a in s.c.CTRL else 'native',n)
            u.update(pe=round(u['us']+u['prep']),first=j==0,rep=i)
            z[state,k,a,j].append(u)
        for (state,k,a,j),rr in z.items():
            assert len(rr)==5 and len({u['path']for u in rr})==1
            for u in rr:
                other=z[state,k,u['path'],j][u['rep']]
                assert all(u[f]==other[f] for f in ('n','path','ix','filtered','recheck','exact','lossy','search'))
        yield tag,x,z
def series(xs,state,j):
    for tag,x,z in xs:
        for k in v.KEYS:
            prices={a:median(round(u['us'])for u in z[state,k,a,j])for a in ARMS}
            chosen={a:z[state,k,a,j][0]['path']for a in ARMS}
            yield tag,k,prices,chosen
def report(xs):
    for state,j in [('cold',0),('warm',0),('warm',2),('cold',2)]:
        rows=list(series(xs,state,j))
        best=lambda costs:min(costs[a]for a in s.c.CTRL)
        print(state,j,'oracle',sum(best(p)for _,_,p,_ in rows))
        for a in ('generic','mux2','mux7'):
            cost=sum(p[choice[a]]for _,_,p,choice in rows)
            own=sum(p[a]for _,_,p,choice in rows)
            vals=[(p[choice[a]]/best(p),t,k,choice[a],p[choice[a]],best(p))for t,k,p,choice in rows]
            print(a,cost,own,sum(r[0]<=1.1 for r in vals),max(vals))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
