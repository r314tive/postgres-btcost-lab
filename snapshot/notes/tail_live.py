"""Local libpq clock with independent order and full value checks for each returned row."""
import sys,random,inspect
from collections import defaultdict
if __package__:
    from . import tail_hold as v,reuse_live as prev
else:import tail_hold as v,reuse_live as prev
c=v.c
t=v.t
h=v.h
NAMES=v.NAMES
CLIENT=prev.CLIENT
ARMS=['auto','adapt','full','packed','range']
SEQ=v.SEQ
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='tail_live',arms=ARMS,client=CLIENT[str(q['block'])])
def wire(q,keys,load,control=c.control):
    rng=random.Random(q['tag']+q['suite'])
    lines=["LOAD '$libdir/bt_tail_plugin';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';"]
    labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in q['seq']for a in q['arms']]
        rng.shuffle(seq)
        for k,a in seq:
            lines+=[h.reset(k.startswith('cold')).replace('\n',' ').split('\\gset')[0]+';',
                    '!SELECT id FROM t WHERE a=$1 AND id=$2']
            for j,label in enumerate(q['seq'][k]):
                mode,route=control(a,j)
                cmd,rows=keys[label]
                text,ident=cmd.rsplit(',',1)
                val=text.split("'")[1].ljust(q['width'],'x')
                assert text==f"rpad('{val[:8]}',{q['width']},'x')"
                lines += [f'SET LOCAL plan_cache_mode={mode};',f'SET LOCAL lab.path={route};',f'?{val}|{ident}|{rows}']
                labels.append([k,a,rep,j,label,rows])
            lines+=['SET LOCAL lab.path=0;','#','DEALLOCATE probe;']
            labels.append([k,a,rep,'check'])
    lines+=['ROLLBACK;']
    return c.edit(h.init(q,load)),'\n'.join(lines)+'\n',labels
def render(q):return wire(q,v.args(q),v.d.fixture(q))
def observe(x):
    z=defaultdict(list);counts={}
    for label,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        k,a,i,j=label[:4]
        u=doc['Plan']
        if j=='check':
            n=len(x['params']['seq'][k])
            assert u['C']+u['G']==n
            if a in ('delay','custom'):assert u['C']==n
            elif a!='auto':assert u['G']==n
            else:assert u['C']>=min(5,n)
            counts[k,a,i]=u
        else:
            assert u['ns']>0 and u['n']==label[-1] and len(z[k,a,i])==j
            z[k,a,i].append(dict(k=label[4],n=u['n'],pe=u['ns']/1000))
    assert set(z)==set(counts)
    return z,counts
def cases():
    for tag,x in t.cases('tail_live',jobs,render):yield tag,x,*observe(x)
def report(xs,arms=ARMS):
    rows=list(h.episodes((t,x,z)for t,x,z,w in xs))
    for k in list(xs[0][1]['params']['seq'])+['all']:
        print('client',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in arms])
    print('client rows',sum(u['n']for _,_,z,_ in xs for runs in z.values() for u in runs))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(prev.guest),globals());guest()
    else:report(list(cases()))
