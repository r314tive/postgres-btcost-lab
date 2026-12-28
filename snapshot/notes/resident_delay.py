"""Independent restart replication. Does a one-query delay suffice without sampling?
First measured use of delayed is native; repeat executions use the structural rule.
"""
import sys,random,inspect
from collections import defaultdict
from statistics import median
if __package__:
    from . import resident_chain as v
else:import resident_chain as v
r=v.r
t=v.t
SEP=v.SEP
NAMES=v.NAMES
ARMS=['native','gate','delayed']
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='delay',arms=ARMS)
def render(q):
    with v.n.data():load=v.c.fixture(q,v.n.d.fixture(q));args=v.n.d.keys(q)
    rng=random.Random(q['tag']+'delay')
    scripts=[];labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in q['keys']for a in ARMS]
        rng.shuffle(seq)
        for k,a in seq:
            cmd,rows=args[k]
            lines=v.s.begin()
            lines[0]=lines[0].replace('bt_bitmap','bt_aware')
            lines+=["SET LOCAL work_mem='16384kB';"]
            for j in range(-2,q['horizon']):
                role=('native' if j<=0 else 'subset')if a=='delayed'else a
                lines+=[f'SET LOCAL lab.seed={2311*(rep+1)+73+max(0,j)};',f'SET LOCAL lab.path={r.MODES[role]};']
                prefix='EXPLAIN (BUFFERS, SUMMARY, FORMAT JSON) ' if j<0 else v.s.c.pt.ld.EXPLAIN
                lines+=[prefix+'EXECUTE probe('+cmd+');']
                labels.append([k,a,rep,j,rows])
                if r.MODES[role]>=11:
                    lines+=['SET LOCAL lab.path=0;', "SELECT json_build_array(json_build_object('Plan',lab_sample()::json));"]
                    labels.append([k,a,rep,j,rows,'trace'])
            lines+=['DEALLOCATE probe;','ROLLBACK;']
            scripts.append('\n'.join(lines)+'\n')
    return load.replace('bt_resident','bt_aware'),SEP.join(scripts),labels
def cases():
    for tag,x in t.cases('resident_delay',jobs,render):
        z=defaultdict(list)
        for label,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            k,a,i,j,rows=label[:5]
            if j<0:continue
            if len(label)==6:
                tr=doc['Plan']
                assert tr['mode']==(11 if a=='gate'else 16)
                assert sum(map(len,tr['samples']))==(16 if a=='gate'else 0)
                z[k,a,i][-1].update(trace=tr,new=tr['transfer'])
            else:
                u=v.s.measure(doc,'native',rows)
                assert len(z[k,a,i])==j
                z[k,a,i].append(u)
        for (k,a,i),seq in z.items():
            assert len(seq)==8 and seq[0]['reads']>0
            assert seq[0]['path']==z[k,'native',i][0]['path']
            if a=='delayed':assert len(set(u['path']for u in seq[1:]))==1
        yield tag,x,z
def series(xs,stop=8):
    for tag,x,z in xs:
        for k in x['params']['keys']:
            prices={a:median(sum(round(u['prep']+u['us'])for u in z[k,a,i][:stop])for i in range(3))for a in ARMS}
            yield tag,k,prices
def report(xs):
    for stop in (1,2,4,8):
        rows=list(series(xs,stop))
        print('delay',stop,[(a,sum(d[a]for _,_,d in rows),sum(d[a]>1.1*d['native']for _,_,d in rows))for a in ARMS])
    for a in ARMS:
        print('changed',a,sum(len(set(u['path']for u in runs))>1 for tag,x,z in xs for (k,b,i),runs in z.items()if b==a))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(v.cold.guest),globals())
        guest()
    else:report(list(cases()))
