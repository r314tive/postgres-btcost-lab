"""Counterfactual MCV aggregates in a private test cluster. One complete sample,
paired cost branches and end-to-end timings. EXPLAINs do not drive costs.
"""
import inspect,sys,random
from statistics import median
from collections import defaultdict,Counter
if __package__:from . import heap_pair as pair,heap_localcost as cost
else:import heap_pair as pair,heap_localcost as cost
t=pair.t
hp=pair.hp
u=pair.u
NAMES=['btmcvheap']
ARMS=cost.ARMS
def jobs():
    for tag,q in pair.jobs():yield tag,dict(q,order=NAMES,runs=9)
def render(q):
    seed=random.Random(q['tag']+'mcv')
    sql=['SET max_parallel_workers_per_gather=0;','SET max_parallel_maintenance_workers=0;']
    labels=[]
    for i in range(-1,4):
        order=['off','collect']
        if i%2==0 and i>=0:order.reverse()
        if i==3:order=['off','collect']
        for mode in order:
            sql+=["SET application_name='lab_"+mode+"';",r"SELECT clock_timestamp() AS ts \gset",
                  "ANALYZE t(a);", """SELECT json_build_array(json_build_object('Plan',json_build_object(
                    'us',extract(epoch FROM clock_timestamp()- :'ts'::timestamptz)*1e6,
                    'kind',stakind5,'extra',stanumbers5,'freq',stanumbers1,
                    'vals',(SELECT most_common_vals::text::text[] FROM pg_stats
                              WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited))))
                    FROM pg_statistic WHERE starelid='t'::regclass AND staattnum=3 AND NOT stainherit;"""]
            labels.append([i,3,mode,0])
    # Mirror heap_pair's randomized client, substituting only the five modes.
    env=dict(vars(pair),ARMS=ARMS)
    exec(inspect.getsource(pair.render),env)
    setup,probe,lb=env['render'](q)
    assert 'LOAD' not in probe
    return setup,'\n'.join(sql)+'\n--COLLECT--\n'+probe,labels+lb
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        setupstat,rest=probe.split('--COLLECT--')
        first,last=rest.split('--BOUNDARY--')
        raw=sql(setupstat)+run([exe],first.lstrip(),timeout=125)+sql(last)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('heap_local',jobs,render):
        q=x['params'];z=defaultdict(list);p={};tm=defaultdict(list);occ=None
        assert 'LOAD' not in x['probe']and 'lab.path' not in x['probe']
        for (i,h,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if h==3:
                data=doc['Plan']
                if i>=0:tm[arm].append(data['us'])
                assert data['us']>0
                if arm=='off':assert data['kind']==0 and data['extra']is None
                else:
                    assert data['kind']==cost.KIND and data['extra'][0]==q['n']
                    vals=data['vals']
                    assert len(vals)==len(data['extra'])-1
                    now={int(key[1:8]):int(n) for key,n in zip(vals,data['extra'][1:],strict=True)}
                    if occ:assert occ==now
                    occ=now
            elif h==2:
                val=hp.d.c.read(doc)
                assert val['n']==1
                if i>=0:p[arm,k]=val
            elif k:
                assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                if i>=0:z[arm,i,h].append(doc['Plan']['ns']/1000)
            else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==len(ARMS)*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==8*len(ARMS)
        assert len(tm['off'])==len(tm['collect'])==4
        yield tag,x,z,p,occ,tm
def report(xs):
    env=dict(vars(pair),ARMS=ARMS)
    exec(inspect.getsource(pair.table),env)
    exec(inspect.getsource(pair.report),env)
    env['report']([r[:4] for r in xs])
    print('analyze microseconds incl query', [sum(median(r[5][k])for r in xs)for k in ('off','collect')])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
