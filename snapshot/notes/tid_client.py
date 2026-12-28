"""No path hooks or EXPLAIN during the libpq session. The last session
measures the selected paths independently after the timed series."""
import inspect,sys,random
from statistics import median
from collections import defaultdict,Counter
if __package__:from . import tid_design as d,tid_cost as cost,heap_stale as s
else:import tid_design as d,tid_cost as cost,heap_stale as s
m=s.m
hp=d.hp
t=hp.t
u=m.u
ARMS=cost.ARMS
NAMES=['bttid']
COLLECT="SET max_parallel_maintenance_workers=0;\nSET application_name='lab_collect';\nANALYZE t(a);\n"+s.META+"\n"
def jobs():
    for tag,q in d.stream():yield tag,dict(q,client=u.pr.CLIENT[str(q['block'])],order=NAMES,runs=11)
def render(q):
    env=dict(vars(m.pair),ARMS=ARMS,fixture=d.fixture)
    src=inspect.getsource(m.pair.render).replace('hp.fixture(q)','fixture(q)').replace("'heap6'","'split-cost'")
    exec(src,env)
    setup,probe,labels=env['render'](q)
    return setup,COLLECT+'--COLLECT--\n'+probe,[[-1,3,'collect',0]]+labels
def verify_mcv(x,stat):
    q=x['params']
    assert stat['kind']==cost.KIND and stat['extra'][0]==q['n']
    assert len(stat['vals'])+3==len(stat['extra'])
    assert stat['extra'][-2]*65536+stat['extra'][-1]==int(x['physical'][0]['relfilenode'])
    info={int(v[1:8]):(round(f*q['n']),int(count))for v,f,count in zip(stat['vals'],stat['freq'],stat['extra'][1:-2],strict=True)}
    for k in range(1,9):
        n,obs=info[k]
        assert n==q['sizes'][k-1] and 0<obs<=n
        if 'heap_pages'in q:assert obs==q['heap_pages'][k-1]
    return [info[k][1] for k in range(1,9)]
def cases():
    for tag,x in t.cases('tid_client',jobs,render):
        q=x['params'];z=defaultdict(list);p={};raw={}
        assert 'LOAD' not in x['probe']and 'lab.path' not in x['probe']
        for (i,h,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if h==3:occ=verify_mcv(x,doc['Plan'])
            elif h==2:
                val=hp.d.c.read(doc)
                assert val['n']==1
                if i>=0:p[arm,k]=val
            elif k:
                assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                if i>=0:
                    val=doc['Plan']['ns']/1000
                    z[arm,i,h].append(val)
                    raw[arm,i,h,k]=val
            else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==len(ARMS)*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==8*len(ARMS) and len(raw)==8*len(z)
        yield tag,x,z,p,occ,raw
def table(xs):
    return {tag:{a:median((sum(z[a,i,0])+sum(z[a,i,1]))/2 for i in range(x['params']['runs'])) for a in ARMS}for tag,x,z,*_ in xs}
def fresh(xs):return [r for r in xs if r[1]['params']['panel']!='witness']
def report(xs):
    print(ARMS)
    for panel in ('witness','tid_grid','tid_tail','fan','long',8,32,None):
        rr=[r for r in (xs if panel=='witness' else fresh(xs)) if panel is None or panel in (r[1]['params']['panel'],r[1]['params']['block'])]
        if not rr:continue
        a=table(rr)
        sums=[round(sum(t[k]for t in a.values()),2)for k in ARMS]
        changes=[sum(p[v,k]['path']!=p['unit',k]['path']for t,x,z,p,*_ in rr for k in range(1,9))for v in ARMS]
        print(panel,len(rr),sums,changes)
    for arm in ARMS:
        print(arm,u.compare(table(fresh(xs)),'unit',arm)[2:])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(m.guest),globals());guest()
    else:report(list(cases()))
