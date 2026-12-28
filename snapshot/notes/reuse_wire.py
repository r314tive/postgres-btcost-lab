"""Independent libpq protocol run without EXPLAIN. All result rows are checked."""
from collections import defaultdict,Counter
from statistics import median
import random,sys,inspect
if __package__:
    from . import reuse_hold as v
else:import reuse_hold as v
m=v.m
h=m.h
t=m.t
CLIENT={
  "source": "55b338d469a2d68e7164647bb8cbf9fe1714c98d3b40470c2791e3d84b121507",
  "8": [
    "1b1d084c963ba38c7ce331747b1ebf00cc3cfc562fa9ca72da653f2194ac1ba7",
    "3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d"
  ],
  "32": [
    "9ff2280fc83fb62701fafc93149f78f3c588bf6da2ea7195208a0028f9a62dd5",
    "76bdaa80bada7e069783fb472167356052abdc4f5b668a95b02a2828c974259b"
  ]
}
NAMES=['base']
ARMS=['auto','custom','generic','delay','mux7']
SEQ={k:h.SEQ[k]for k in ('tiny','wide','rare','empty')}
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='wire',reps=5,arms=ARMS,seq=SEQ,client=CLIENT[str(q['block'])])
def render(q):
    keys=v.args(q)
    rng=random.Random(q['tag']+q['suite'])
    lines=["LOAD '$libdir/bt_mux';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';"]
    labels=[]
    for rep in range(q['reps']):
        seq=[(k,a)for k in q['seq']for a in q['arms']]
        rng.shuffle(seq)
        for k,a in seq:
            lines+=[h.reset(False).replace('\n',' ').split('\\gset')[0]+';',
                    '!SELECT id FROM t WHERE a=$1 AND id=$2']
            for j,label in enumerate(q['seq'][k]):
                mode,route=m.setting(a,j)
                cmd,rows=keys[label]
                text,ident=cmd.rsplit(',',1)
                val=text.split("'")[1].ljust(q['width'],'x')
                assert text==f"rpad('{val[:8]}',{q['width']},'x')"
                lines += [f'SET LOCAL plan_cache_mode={mode};',f'SET LOCAL lab.path={route};',f'?{val}|{ident}|{rows}']
                labels.append([k,a,rep,j,label,rows])
            lines+=['SET LOCAL lab.path=0;','#','DEALLOCATE probe;']
            labels.append([k,a,rep,'check'])
    lines+=['ROLLBACK;']
    return h.init(q,v.d.fixture(q)).replace('bt_aware','bt_mux'),'\n'.join(lines)+'\n',labels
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
    for tag,x in t.cases('reuse_wire',jobs,render):
        z=defaultdict(list);counts={}
        for label,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            k,a,i,j=label[:4]
            u=doc['Plan']
            if j=='check':
                assert u['C']+u['G']==16
                if a in ('delay','custom'):assert u['C']==16
                elif a in ('generic','mux7'):assert u['G']==16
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
