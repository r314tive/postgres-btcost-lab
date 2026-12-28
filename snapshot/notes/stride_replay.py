"""Follow-up on a selected counterexample, not part of the transfer score.
All arms use an identical libpq session and two backend orders. Charge
a custom plan or reuse a generic plan with the first execution excluded.
"""
import inspect,sys,random
from statistics import median
from collections import defaultdict
if __package__:from . import stride_wire as client
else:import stride_wire as client
t=client.t
w=client.w
u=client.u
s=client.s
NAMES=['base','btstride','btstrideblend']
CASES={'short-b32-g3-k6017':3,'short-b32-g13-k2277':4,'short-b32-g90-k350':7,
       'mixed-b32-trials-mix':7,'mixed-b32-trials-cluster':7}
MODES=['force_custom_plan','force_generic_plan']
def jobs():
    for tag,q in s.stream():
        if tag in CASES:yield tag,dict(u.params(q,NAMES,31,'repeat'),which=CASES[tag])
def render(q):
    k=q['which']
    z=s.s.p.ID+43*(q['offsets'][k-1]+k)
    lines=["LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';"]
    rng=random.Random(q['tag']+'replay')
    labels=[]
    groups=[(m,a)for m in MODES for a in q['arms']]
    rng.shuffle(groups)
    for mode,arm in groups:
        lines+=['SET LOCAL lab.path='+str(s.s.d.c.ACT.index(arm))+';',
                'SET LOCAL plan_cache_mode='+mode+';','!SELECT id FROM t WHERE a=$1 AND id=$2']
        for i in range(-2,q['runs']):
            lines+=['?'+f's{k:07d}'.ljust(q['width'],'x')+'|'+str(z)+'|1']
            labels.append([mode,arm,i])
        lines+=['SET LOCAL lab.path=0;','#','DEALLOCATE probe;']
        labels.append([mode,arm,None])
    return s.fixture(q),'\n'.join(lines+['ROLLBACK;'])+'\n',labels
def cases():
    for tag,x in t.cases('stride_replay',jobs,render):
        q=x['params']
        z=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            for (mode,arm,i),doc in zip(x['labels'],part['plans'],strict=True):
                a=doc['Plan']
                if i is None:
                    assert a['C']+a['G']==q['runs']+2 and a['C'if mode==MODES[1]else'G']==0
                else:
                    assert a['n']==1 and a['ns']>0
                    if i>=0:z[v,mode,arm].append(a['ns']/1000)
        assert len(z)==len(MODES)*len(NAMES)*len(q['arms']) and all(len(r)==62 for r in z.values())
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        print(tag,x['params']['which'])
        for mode in MODES:
            for v in NAMES:
                raw=[median(z[v,mode,arm])for arm in x['params']['arms']]
                print(mode[6:9],v,[round(r,2)for r in raw],round(min(raw[2:])/raw[1],3))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
