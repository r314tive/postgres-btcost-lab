"""Independent restart series. Same two policies, 16 MiB, all 72 queries."""
from collections import defaultdict,Counter
import random,sys,inspect
from statistics import median
if __package__:
    from . import clock_hold as h,clock_cold as cold
else:
    import clock_hold as h,clock_cold as cold
s=h.s
t=s.t
SEP=cold.SEP
NAMES=['base']
POLICIES=['native','transfer']
def jobs():
    for tag,q in h.jobs():
        yield tag,dict(q,suite='shift',order=NAMES,reps=3)
def render(q):
    args=h.d.keys(q)
    rng=random.Random(q['tag']+'restart')
    scripts=[];labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in args for a in POLICIES]
        rng.shuffle(seq)
        for j,(k,a)in enumerate(seq):
            cmd,n=args[k]
            lines=s.begin()
            lines[0]=lines[0].replace('bt_bitmap','bt_clock')
            lines+=["SET LOCAL work_mem='16384kB';",f"SET LOCAL lab.path={h.ARMS.index(a)};"]
            for step in range(4):
                lines+=[s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
                labels.append([k,a,rep,j,step,n])
            lines+=['DEALLOCATE probe;','ROLLBACK;']
            scripts.append('\n'.join(lines)+'\n')
    load=h.d.fixture(q)+s.c.load_hook().replace('bt_bitmap','bt_clock').replace(s.c.LIB,q['hook'])
    return load,SEP.join(scripts),labels
def cases():
    for tag,x in t.cases('clock_shift',jobs,render):
        z=defaultdict(list)
        for (k,a,i,j,step,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            r=s.measure(doc,'native',n)
            assert bool(r['reads'])==(step==0)
            z[k,a,step==0].append(r)
            first=z[k,a,True][0]
            assert all(r[j]==first[j] for j in ('path','n','exact','lossy','filtered','recheck','search'))
        yield tag,x,z
def med(rs):return median(round(r['us']+r['prep'])for r in rs)
def points():
    for tag,x,z in cases():
        for k in h.d.keys(x['params']):
            path=tuple(z[k,a,False][0]['path']for a in POLICIES)
            cost=tuple(med(z[k,a,b])for b in (False,True)for a in POLICIES)
            yield tag,k,path,cost
def report():
    rows=list(points())
    assert len(rows)==72
    for scope in ('all','switched','opposite'):
        part=[q for q in rows if scope=='all'or q[2][0]!=q[2][1] and
              (scope=='switched'or (q[3][0]-q[3][1])*(q[3][2]-q[3][3])<0)]
        print(scope,len(part),tuple(map(sum,zip(*(q[3]for q in part)))))
        for i in (0,2):
            ratio=lambda t:t[3][i+1]/t[3][i]
            print(('warm','cold')[i//2],sum(ratio(q)<1 for q in part),sum(ratio(q)>1.1 for q in part),min(part,key=ratio),max(part,key=ratio))
    for k in h.d.PROBES:
        print(k[0],tuple(map(sum,zip(*(q[3]for q in rows if q[1]==k[0])))))
if __name__=='__main__':
    if '--guest'in sys.argv:
        # Use the same isolated restart procedure as the seven-path controls.
        exec(inspect.getsource(cold.guest),globals())
        guest()
    else:report()
