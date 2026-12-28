"""Independent libpq protocol run without EXPLAIN. All result rows are checked."""
from collections import defaultdict,Counter
from statistics import median
import random,sys,inspect
if __package__:
    from . import reuse_wire as w,reuse_test as v
else:import reuse_wire as w,reuse_test as v
m=v.m
h=m.h
t=m.t
CLIENT=w.CLIENT
NAMES=['base']
ARMS=['auto','delay','mux7','adapt','cpu']
SEQ=v.SEQ
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='wire_follow',reps=5,arms=ARMS,seq=SEQ,client=CLIENT[str(q['block'])])
def render(q):
    keys=v.args(q)
    rng=random.Random(q['tag']+q['suite'])
    lines=["LOAD '$libdir/bt_adapt';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';"]
    labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in q['seq']for a in q['arms']]
        rng.shuffle(seq)
        for k,a in seq:
            lines+=[h.reset(k.startswith('cold')).replace('\n',' ').split('\\gset')[0]+';',
                    '!SELECT id FROM t WHERE a=$1 AND id=$2']
            for j,label in enumerate(q['seq'][k]):
                mode,route=v.a.control(a,j)
                cmd,rows=keys[label]
                text,ident=cmd.rsplit(',',1)
                val=text.split("'")[1].ljust(q['width'],'x')
                assert text==f"rpad('{val[:8]}',{q['width']},'x')"
                lines += [f'SET LOCAL plan_cache_mode={mode};',f'SET LOCAL lab.path={route};',f'?{val}|{ident}|{rows}']
                labels.append([k,a,rep,j,label,rows])
            lines+=['SET LOCAL lab.path=0;','#','DEALLOCATE probe;']
            labels.append([k,a,rep,'check'])
    lines+=['ROLLBACK;']
    return h.init(q,v.d.fixture(q)).replace('bt_aware','bt_adapt'),'\n'.join(lines)+'\n',labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        raw=run([exe],probe,timeout=125)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('reuse_live',jobs,render):
        z=defaultdict(list);counts={}
        for label,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            k,a,i,j=label[:4]
            u=doc['Plan']
            if j=='check':
                assert u['C']+u['G']==12
                if a in ('delay','custom'):assert u['C']==12
                elif a in ('generic','mux7','adapt','cpu'):assert u['G']==12
                else:assert u['C']>=5
                counts[k,a,i]=u
            else:
                assert u['ns']>0 and u['n']==label[-1] and len(z[k,a,i])==j
                z[k,a,i].append(dict(k=label[4],n=u['n'],pe=u['ns']/1000))
        assert set(z)==set(counts)
        yield tag,x,z,counts
def report(xs):
    rows=list(h.episodes((t,x,z)for t,x,z,w in xs))
    for k in list(SEQ)+['all']:
        print('client',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in ARMS])
    print('client rows',sum(u['n']for _,_,z,_ in xs for runs in z.values() for u in runs))
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
