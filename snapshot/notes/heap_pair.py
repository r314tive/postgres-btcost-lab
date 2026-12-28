"""Crossover experiment. Same backend, six mirrored decisions, matched key orders."""
import sys,random,inspect
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import heap_plan as hp,heap_cost as hc,stride_pair as pair
else:import heap_plan as hp,heap_cost as hc,stride_pair as pair
t=hp.t
u=pair.w.u
NAMES=['btheapdiag']
ARMS=hc.ARMS
def jobs():
    for tag,q in hp.stream():
        yield tag,dict(q,client=u.pr.CLIENT[str(q['block'])],order=NAMES,runs=9)
def render(q):
    rng=random.Random(q['tag']+'heap6')
    head=['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
          "SET LOCAL work_mem='16384kB';","SET LOCAL plan_cache_mode=force_custom_plan;"]
    lines=head.copy()
    labels=[]
    ids={k:hp.p.ID+43*(off+k) for k,off in enumerate(q['offsets'],1)}
    for i in range(-1,q['runs']):
        keys=list(range(1,9));rng.shuffle(keys)
        order=ARMS.copy();rng.shuffle(order)
        for h,arms in enumerate((order,order[::-1])):
            for arm in arms:
                lines+=["SET LOCAL application_name='lab_"+arm+"';",'!SELECT id FROM t WHERE a=$1 AND id=$2']
                for j in keys:
                    lines+=['?'+f's{j:07d}'.ljust(q['width'],'x')+'|'+str(ids[j])+'|1']
                    labels.append([i,h,arm,j])
                lines+=['#','DEALLOCATE probe;']
                labels.append([i,h,arm,0])
    lines+=['ROLLBACK;','--BOUNDARY--']+head+["PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;"]
    for i in (-1,0):
        for arm in ARMS:
            lines+=["SET LOCAL application_name='lab_"+arm+"';"]
            for j in range(1,9):
                lines+=[hp.d.c.pt.ld.EXPLAIN+"EXECUTE probe('"+f's{j:07d}'.ljust(q['width'],'x')+"','"+str(ids[j])+"');"]
                labels.append([i,2,arm,j])
    return hp.fixture(q),'\n'.join(lines+['ROLLBACK;'])+'\n',labels
def cases():
    for tag,x in t.cases('heap_pair',jobs,render):
        q=x['params']
        assert 'LOAD' not in x['probe']and 'lab.path' not in x['probe']
        z=defaultdict(list);p={}
        for (i,h,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if h==2:
                val=hp.d.c.read(doc)
                assert val['n']==1
                if i>=0:p[arm,k]=val
            elif k:
                assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                if i>=0:z[arm,i,h].append(doc['Plan']['ns']/1000)
            else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==len(ARMS)*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==8*len(ARMS)
        yield tag,x,z,p
def table(xs):
    ret={}
    for tag,x,z,p in xs:
        def clock(k,i):return (sum(z[k,i,0])+sum(z[k,i,1]))/2
        ret[tag]={arm:median(clock(arm,i) for i in range(x['params']['runs'])) for arm in ARMS}
    return ret
def report(xs):
    for group in ('witness','short','long','heap_twins',None):
        for block in (8,32,None):
            rr=[r for r in xs if (r[1]['params']['stage']==group if group else r[1]['params']['stage']!='witness')and (not block or r[1]['params']['block']==block)]
            if not rr:continue
            a=table(rr)
            sums=[round(sum(v[k]for v in a.values()),2)for k in ARMS]
            changes=[sum(p[v,k]['path']!=p['off',k]['path']for t,x,z,p in rr for k in range(1,9))for v in ARMS]
            print(group,block,len(rr),sums,changes,u.compare(a,'off','unit')[2:5])
    for tag,v in table(xs).items():print(tag,*[round(x,2)for x in v.values()])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(pair.guest),globals());guest()
    else:report(list(cases()))
