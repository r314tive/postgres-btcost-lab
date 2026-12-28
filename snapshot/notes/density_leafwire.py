"""Independent paired client check of AM-only changes, no planner changes.
Primary automatic plan on eight new tables. Secondary measurements include
a forced plain I and eight adversarial tables with identical separators.
"""
import sys,random,inspect
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import density_wire as c,density_amrun as m
else:import density_wire as c,density_amrun as m
e=m.e
t=e.t
w=c.w
NAMES=m.NAMES
POLICY={'auto':('auto',0),'i':('force_custom_plan',2),'generic':('force_generic_plan',0)}
def stream():
    for b,k,wid,n in [(8,29,116,45848),(32,118,204,49124)]:
        for layout in ['pile','fan','mixed','grow']:
            tag=f'leaf-b{b}-k{k}-n{n}-{layout}'
            q=dict(tag=tag,k=k,initial=4*k,n=n,width=wid,block=b,layout=layout,arms=e.p.ARM,
                   sizes=[14,31,104,219,392,734,1651,3342],hook=e.d.c.LIB,hook_build=e.d.c.BUILD)
            yield tag,e.v.params(q,'leaf')
    for tag,q in e.twin.jobs0():
        if q['layout']in ('none','early','middle','late'):yield tag,q
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,client=c.pr.CLIENT[str(q['block'])],order=order+order[::-1],runs=7)
def render(q):
    sql=e.fixture(q)
    lines=["LOAD '$libdir/bt_bitmap';",'SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
           "SET LOCAL work_mem='16384kB';"]
    rng=random.Random(q['tag']+'wire')
    labels=[]
    for i in range(-1,q['runs']):
        keys=list(range(1,9));rng.shuffle(keys)
        modes=list(POLICY);rng.shuffle(modes)
        if i==-1:modes=['i','auto']
        for mode in modes:
            cache,arm=POLICY[mode]
            lines+=['SET LOCAL lab.path='+str(arm)+';','SET LOCAL plan_cache_mode='+cache+';','!SELECT id FROM t WHERE a=$1 AND id=$2']
            for j in keys:
                lines+=['?'+f's{j:07d}'.ljust(q['width'],'x')+'|'+str(3100000019+43*j)+'|1']
                labels.append([i,mode,j])
            lines+=['SET LOCAL lab.path=0;','#','DEALLOCATE probe;']
            labels.append([i,mode,0])
    lines+=['ROLLBACK;']
    return sql,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('density_leafwire',jobs,render):
        z=defaultdict(list);cnt=Counter()
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if not k:
                    assert u['C']+u['G']==8 and (u['C']==8 if mode=='i'else u['G']==8 if mode=='generic'else u['C']>=5)
                    if i>=0:cnt[part['v'],mode,u['G']]+=1
                else:
                    assert u['n']==1 and u['ns']>0
                    if i>=0:z[part['v'],mode,0 if b<=2 else 1,i].append(dict(k=k,pe=u['ns']/1000))
        assert len(z)==3*3*2*7 and all(len(rr)==8 for rr in z.values())
        for mode in POLICY:
            assert len({tuple(cnt[v,mode,k]for k in range(9))for v in NAMES})==1
        yield tag,x,z,cnt
def prices(xs,stage,mode,order=True):
    return [(t,[c.pr.prices(z,v,mode,order) for v in NAMES])for t,x,z,_ in xs if x['params']['stage']==stage]
def report(xs):
    for stage in ('leaf','twin'):
        for mode in POLICY:
            for order in (0,1,True):
                rr=prices(xs,stage,mode,order)
                print(stage,mode,repr(order),[round(sum(u[j]for _,u in rr),1)for j in range(3)],
                      [max((round(u[j]/u[0],3),t)for t,u in rr)for j in [1,2]])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
