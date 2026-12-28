"""Cost of 8 consecutive custom plans from a fresh backend. No fixture eviction.
Primary cost per table/argument/policy = median over three sums of P+E.
The first choice affects later states. No conditioning on observed winner.
"""
from collections import Counter,defaultdict
from statistics import median
import random,sys,inspect
if __package__:
    from . import resident_new as n,clock_cold as cold
else:import resident_new as n,clock_cold as cold
r=n.r
c=r.c
t=r.t
s=r.s
SEP=cold.SEP
NAMES=r.NAMES
ARMS=['native','transfer','gate','subset','edges']
def jobs():
    for tag,q in n.jobs():
        yield tag,dict(q,suite='chain',arms=ARMS,reps=3,horizon=8,states=['fresh'])
def render(q):
    with n.data():load=c.fixture(q,n.d.fixture(q));args=n.d.keys(q)
    rng=random.Random(q['tag']+'chain')
    scripts=[];labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in q['keys']for a in ARMS]
        rng.shuffle(seq)
        for k,a in seq:
            cmd,rows=args[k]
            lines=s.begin()
            lines[0]=lines[0].replace('bt_bitmap','bt_aware')
            lines+=["SET LOCAL work_mem='16384kB';"]
            for j in range(-2,q['horizon']):
                lines+=[f'SET LOCAL lab.seed={1009*(rep+1)+17+max(0,j)};',f'SET LOCAL lab.path={r.MODES[a]};']
                prefix='EXPLAIN (BUFFERS, SUMMARY, FORMAT JSON) ' if j<0 else s.c.pt.ld.EXPLAIN
                lines+=[prefix+'EXECUTE probe('+cmd+');']
                labels.append([k,a,rep,j,rows])
                if r.MODES[a]>=11:
                    lines+=['SET LOCAL lab.path=0;', "SELECT json_build_array(json_build_object('Plan',lab_sample()::json));"]
                    labels.append([k,a,rep,j,rows,'trace'])
            lines+=['DEALLOCATE probe;','ROLLBACK;']
            scripts.append('\n'.join(lines)+'\n')
    return load.replace('bt_resident','bt_aware'),SEP.join(scripts),labels
def cases():
    for tag,x in t.cases('resident_chain',jobs,render):
        z=defaultdict(list)
        for label,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            k,a,i,j,rows=label[:5]
            if j<0:continue
            if len(label)==6:
                tr=doc['Plan']
                assert tr['mode']==r.MODES[a] and sum(map(len,tr['samples']))<=16
                z[k,a,i][-1].update(trace=tr,new=tr['transfer'])
            else:
                u=s.measure(doc,'native',rows)
                assert len(z[k,a,i])==j
                z[k,a,i].append(u)
        for (k,a,i),seq in z.items():
            assert len(seq)==8 and seq[0]['reads']>0
            for u in seq:
                if a in ('native','transfer'):continue
                ctrl='transfer'if u['new']else 'native'
                assert u['path']==z[k,ctrl,i][0]['path']
        yield tag,x,z
def series(xs,stop=8):
    for tag,x,z in xs:
        for k in x['params']['keys']:
            prices={a:median(sum(round(u['prep']+u['us'])for u in z[k,a,i][:stop])for i in range(3))for a in ARMS}
            yield tag,k,prices
def report(xs):
    for stop in (1,2,4,8):
        rows=list(series(xs,stop))
        print('horizon',stop,[(a,sum(d[a]for _,_,d in rows),sum(d[a]>1.1*d['native']for _,_,d in rows))for a in ARMS])
    for a in ARMS:
        print('switched',a,sum(len(set(u['path']for u in runs))>1 for tag,x,z in xs for (k,b,i),runs in z.items()if b==a))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(cold.guest),globals())
        guest()
    else:report(list(cases()))
