"""Independent replays of frozen binaries and two specified holdout draws.
Access the original SQL generator, preserve its DDL, warm each control,
then time the exact four-column result via libpq after plan instrumentation.
"""
from pathlib import Path
import sys,inspect,json,hashlib,copy
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import triallab as t,cold_pq as pq
else:import triallab as t,cold_pq as pq
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import versions_sweep as vs
NAMES=['base','project','btmiss']
CLIENT={'source':'ec4c1c6ce14db705385d75b689e38f384f18a2cd4ad70af863b9aad265cd2ad3',
        '8':['2ca4dd8bf64feaf592c5ad30156c23a9e05e0c74b032bae14c8e20010808d108','3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d'],
        '32':['261813bbf2795ecb3a64137d93481306d01ffc69f7d97f53d564dd92cefa4143','76bdaa80bada7e069783fb472167356052abdc4f5b668a95b02a2828c974259b']}
DESIGN=[('t002643',8,78,500,0,'dirty','custom',4),('t002654',8,51,4398,3500,'held','generic',1.1)]
ARMS=('native','u','ver','seq')
def series(design):
    for src,b,n,updates,bloat,state,mode,rpc in design:
        p=dict(bloat=bloat,family='versions',horizon=state,include=True,mode=mode,n=n,padding=0,rpc=rpc,updates=updates)
        for flip in range(2):
            for j in range(3):
                tag=f'{src}-{flip}-{j}'
                order=NAMES[j:]+NAMES[:j]
                yield tag,dict(tag=tag,source=src,order=order+order[::-1],block=b,p=p,flip=flip,
                               plan_reps=8,rounds=31,warm=5,client=CLIENT[str(b)])
def jobs():yield from series(DESIGN)
STATS=t.STATS.replace("tablename='t'","tablename='acct'")
COUNTS="""SELECT json_build_array(json_build_object('Plan',json_build_object(
'horizon',(SELECT count(*) FROM pg_prepared_xacts WHERE gid='bt_hold'),
'del',(SELECT n_tup_del FROM pg_stat_all_tables WHERE relid='acct'::regclass),
'upd',(SELECT n_tup_upd FROM pg_stat_all_tables WHERE relid='acct'::regclass),
'hot',(SELECT n_tup_hot_upd FROM pg_stat_all_tables WHERE relid='acct'::regclass),
'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass),
'live',(SELECT n_live_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass),
'idx',(SELECT json_object_agg(indexrelname,json_build_array(idx_scan,idx_tup_read,idx_tup_fetch))
       FROM pg_stat_all_indexes WHERE relid='acct'::regclass))));
"""
def arms(q):
    p=q['p']
    a=[('hot',7,max(1000,p['n'])+p['updates']if p['updates']else 7),('cold',8,8)]
    if q['flip']:a.reverse()
    return [(kind,vs._PREFIX+f'{key:040d}',ver)for kind,key,ver in a]
def start(arm):
    s=['BEGIN;']
    if arm in ('u','ver'):
        drop='acct_u'if arm=='ver'else'acct_ver'
        s+=['DROP INDEX '+drop+';','SET LOCAL enable_seqscan = off;']
    if arm=='seq':
        s+=['SET LOCAL enable_'+a+' = off;'for a in ('indexscan','bitmapscan','indexonlyscan')]
    return s
def render(q):
    p=q['p']
    setup=vs.render(p).split('SET random_page_cost',1)[0]
    lines=[f"SET random_page_cost = {p['rpc']};",f"SET plan_cache_mode = force_{p['mode']}_plan;"]
    labels=[]
    query='SELECT * FROM acct WHERE code = $1 AND ver = $2'
    out=[];keys=arms(q)
    for arm in ARMS:
        out+=start(arm)+['PREPARE bt_probe(text,int) AS '+query+';']
        for k,arg,ver in keys:
            for j in range(q['plan_reps']):
                out.append(f"{vs._EXPLAIN} EXECUTE bt_probe('{arg}', {ver});")
                labels.append(['plan',arm,k,j])
        out+=['DEALLOCATE bt_probe;','ROLLBACK;']
    cmd=[]
    for arm in ARMS:
        cmd+=start(arm)+['!'+query]
        for j in range(-q['warm'],q['rounds']):
            for k,arg,ver in (keys if j%2==0 else keys[::-1]):
                cmd.append(f'?{arg}|{ver}|1');labels.append(['wire',arm,k,j])
        cmd+=['#','DEALLOCATE probe;','ROLLBACK;'];labels.append(['clock',arm,'both',0])
    labels=[['start','stat','both',0],*labels,['end','stat','both',0]]
    return setup,'\n'.join(lines+out+['--LIBPQ--']+lines+cmd)+'\n',labels
def guest(jobs=jobs):
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'cold-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        plan,wire=probe.split('--LIBPQ--\\n')
        raw=sql(COUNTS)+sql(plan)+run([exe],wire,timeout=125)+sql(COUNTS)""")
    src=src.replace('STATS=STATS,aux=aux','STATS=STATS,COUNTS=COUNTS,aux=aux')
    src=src.replace('physical_query=PHYS,statistics_query=STATS','physical_query=PHYS,statistics_query=STATS,counters_query=COUNTS')
    env=dict(vars(t),STATS=STATS,COUNTS=COUNTS)
    exec(src,env)
    env['guest'](jobs,render)
def cases(name='cold_repeat',jobs=jobs):
    assert CLIENT==json.loads(Path(__file__).with_name('cold_pq.json').read_bytes()) and pq.fingerprint()==CLIENT['source']
    env=dict(vars(t),STATS=STATS)
    exec(inspect.getsource(t.cases),env)
    for tag,x in env['cases'](name,jobs,render):
        q=x['params'];p=q['p']
        assert x['counters_query']==COUNTS
        assert sorted(q['order'][:3])==sorted(NAMES)and q['order']==q['order'][::-1]
        z=defaultdict(list);m={}
        for i,part in enumerate(x['parts']):
            for (typ,arm,k,j),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if typ in ('start','end'):
                    assert u['horizon']==int(p['horizon']=='held')
                    m[i,typ]=u
                elif typ=='plan':
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    if arm!='native':assert path==('seq'if arm=='seq'else 'acct_'+arm),(tag,path,arm)
                    z[i,arm,k,typ].append((path,b,u['Total Cost'],doc['Execution Time'],doc['Planning Time']))
                elif typ=='clock':
                    assert u['C']+u['G']==(q['rounds']+q['warm'])*2
                    assert u['C'if p['mode']=='generic'else'G']==0
                else:
                    assert typ=='wire'and u['n']==1 and u['ns']>0
                    if j>=0:z[i,arm,k,typ].append(u['ns']/1000)
        yield tag,x,z,m
def report(xs):
    for tag,x,z,m in xs:
        print(tag,m[0,'start']['dead'],[(v,z[i,'native','hot','plan'][0][1],z[i,'native','hot','plan'][1][1],
            z[i,'native','cold','plan'][1][1])for i,v in enumerate(x['params']['order'])])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
