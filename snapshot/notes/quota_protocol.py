"""No EXPLAIN, no loaded path hook and no estimate override in the measured connection.
Compare ABBA/BAAB restarts using the same table. The first eight calls per backend warm it."""
import sys,random,inspect
from statistics import median
from collections import defaultdict,Counter
if __package__:from . import quota_result as v,tail_live as w
else:import quota_result as v,tail_live as w
t=v.t
h=w.h
NAMES=v.NAMES
CLIENT=w.CLIENT
MODES=['force_custom_plan','auto','force_generic_plan']
def jobs():
    for tag,q in v.jobs():
        if q['stage']=='new':
            yield tag,dict(q,client=CLIENT[str(q['block'])],order=q['order']+q['order'][::-1],runs=7)
def render(q):
    sql=v.fixture(q)
    lines=['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
           "SET LOCAL work_mem='16384kB';"]
    rng=random.Random(q['tag']+'wire')
    labels=[]
    for i in range(-1,q['runs']):
        keys=list(range(1,9));rng.shuffle(keys)
        modes=MODES.copy();rng.shuffle(modes)
        if i==-1:modes=['force_custom_plan']
        for mode in modes:
            lines+=['SET LOCAL plan_cache_mode='+mode+';','!SELECT id FROM t WHERE a=$1 AND id=$2']
            for j in keys:
                lines+=['?'+f's{j:07d}'.ljust(q['width'],'x')+'|'+str(3100000019+43*j)+'|1']
                labels.append([i,mode,j])
            lines+=['#','DEALLOCATE probe;']
            labels.append([i,mode,0])
    lines+=['ROLLBACK;']
    return sql,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('quota_protocol',jobs,render):
        z=defaultdict(list);cnt=Counter()
        assert 'LOAD' not in x['probe'] and 'lab.path' not in x['probe']
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if not k:
                    assert u['C']+u['G']==8 and (u['C']==8 if mode=='force_custom_plan'else u['G']==8 if mode=='force_generic_plan'else u['C']>=5)
                    if i>=0:cnt[part['v'],mode,u['G']]+=1
                else:
                    assert u['n']==1 and u['ns']>0
                    if i>=0:z[part['v'],mode,0 if b<=1 else 1,i].append(dict(k=k,pe=u['ns']/1000))
        assert len(z)==2*3*2*7 and all(len(rr)==8 for rr in z.values())
        yield tag,x,z,cnt
def prices(z,v,mode,both=True):
    return h.price([z[v,mode,b,i]for b in (range(2) if both is True else [int(both)])for i in range(7)])
def report(xs):
    for mode in MODES:
        for b in (0,1,True):
            print(mode,repr(b),[(v,round(sum(prices(z,v,mode,b)for _,_,z,_ in xs),1))for v in NAMES])
        print([(tag,round(prices(z,NAMES[-1],mode)/prices(z,'base',mode),3))for tag,_,z,_ in xs])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
