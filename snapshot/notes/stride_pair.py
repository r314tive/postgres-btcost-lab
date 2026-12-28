"""Same binary, same SQL, same backend. Three arms in randomized mirrored rounds.
The diagnostic application_name branch has no interaction with the path hook.
"""
import inspect,sys,random
from statistics import median
from collections import defaultdict
if __package__:from . import stride_wire as w
else:import stride_wire as w
t=w.t
s=w.s
NAMES=['btstrideswitch']
ARMS=['off','dry','use']
def jobs():
    for tag,q in s.stream():
        if q['stage']!='anchor':
            yield tag,dict(q,client=w.u.pr.CLIENT[str(q['block'])],order=NAMES,runs=12)
def render(q):
    rng=random.Random(q['tag']+'same-process')
    head=['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
          "SET LOCAL work_mem='16384kB';","SET LOCAL plan_cache_mode=force_custom_plan;"]
    lines=head.copy()
    labels=[]
    ids={k:s.s.p.ID+43*(off+k) for k,off in enumerate(q['offsets'],1)}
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
                lines+=[s.d.c.pt.ld.EXPLAIN+"EXECUTE probe('"+f's{j:07d}'.ljust(q['width'],'x')+"','"+str(ids[j])+"');"]
                labels.append([i,2,arm,j])
    return s.fixture(q),'\n'.join(lines+['ROLLBACK;'])+'\n',labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        first,last=probe.split('--BOUNDARY--')
        raw=run([exe],first,timeout=125)+sql(last)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('stride_pair',jobs,render):
        q=x['params']
        assert 'LOAD' not in x['probe']and 'lab.path' not in x['probe']
        z=defaultdict(list);p={}
        for (i,h,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if h==2:
                u=s.d.c.read(doc)
                assert u['n']==1
                if i>=0:p[arm,k]=u
            elif k:
                assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                if i>=0:z[arm,i,h].append(doc['Plan']['ns']/1000)
            else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==3*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==24
        yield tag,x,z,p
def table(xs):
    ret={}
    for tag,x,z,p in xs:
        def clock(k,i):return (sum(z[k,i,0])+sum(z[k,i,1]))/2
        ret[tag]={arm:median(clock(arm,i) for i in range(x['params']['runs'])) for arm in ARMS}
    return ret
def report(xs):
    for group in ('short','mix','cluster',None):
        for block in (8,32,None):
            rr=[r for r in xs if (not group or w.group(r[1]['params'])==group) and (not block or r[1]['params']['block']==block)]
            if not rr:continue
            a=table(rr)
            sums=[round(sum(v[k]for v in a.values()),2)for k in ARMS]
            print(group,block,len(rr),sums,w.u.compare(a,'off','use')[2:5])
    print('all',w.u.compare(table(xs),'dry','use'))
    for tag,v in table(xs).items():print(tag,*[round(x,2)for x in v.values()])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
