"""Timing equivalent queries on a partially marked chain; balanced client order."""
from pathlib import Path
import sys,inspect,json
from statistics import median
if __package__:
    from . import horizon_and as a,horizon_pairpq as pq
else:import horizon_and as a,horizon_pairpq as pq
p=a.p;t=p.t
NAMES=p.NAMES
CLIENT={'source':'ffa3425fbd4e0374280145270bb805d51695aaef55a9ecfab13d955466bc6a9c',
'8':['3e15334294caee7ab638ffa601b76a84b0e0e1390c0b04a6cfa90284c8be6d1e','3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d']}
# A and M both use equality. V expresses code as a range, Q both columns.
MODES={'a':a.POINT,'m':a.POINT,'v':a.CONDITIONS['U'],'q':a.RANGE}
def jobs():
    for idx in range(6):
        tag='sq'+str(idx)
        opts=NAMES[idx%3:]+NAMES[:idx%3]
        yield tag,dict(tag=tag,block=8,flip=idx%2,order=opts if idx%2==0 else opts[::-1],
                       warm=8,runs=96,client=CLIENT['8'])
def render(q):
    setup,probe,labels=p.render(q)
    anchor=probe.index("ROLLBACK PREPARED :'later';")
    # Keep the fixture in the test-only schema between psql and the timing client.
    initial=probe[:anchor].replace("SELECT 'cost_xy_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab", "SELECT 'horizon_probe'::text AS lab")
    assert "'horizon_probe'::text" in initial
    labels=labels[:labels.index(['catalog',4,'',0])]
    wire=['SET search_path=horizon_probe,pg_catalog;','SET random_page_cost=1.1;',
          'SET plan_cache_mode=force_generic_plan;']
    def cmd(s,*label):
        wire.append(s);labels.append(list(label))
    keys=['alpha','bravo']
    for k,query in MODES.items():
        cmd('!'+k+query,'prepare',k,'',0)
        if k=='m':wire.append('SET enable_indexscan=off; SET enable_seqscan=off; SET enable_indexonlyscan=off;')
        for key in keys:cmd(f'?{k}{key}|1|1','prime',k,key,0)
    wire.append('RESET enable_indexscan; RESET enable_seqscan; RESET enable_indexonlyscan;')
    for j in range(-q['warm'],q['runs']):
        for i in [0,1,3,2]:
            k='amvq'[(j+i)%4]
            for key in keys if (j//4+i)%2==0 else keys[::-1]:
                cmd(f'?{k}{key}|1|1','wire',k,key,j)
    cmd(""">SELECT json_build_array(json_build_object('Plan',json_object_agg(name,json_build_array(custom_plans,generic_plans)))) FROM pg_prepared_statements;""",'clock','','',0)
    for k in MODES:
        for key in keys:
            cmd(f">{p.d.s.vs._EXPLAIN} EXECUTE {k}('{key}',1);",'post',k,key,0)
    tail=(r"""SET search_path=horizon_probe,pg_catalog;
\set lab horizon_probe
\set later horizon_probe_later
"""+p.PAGES+"ROLLBACK PREPARED :'later';\n"+probe[probe.index('DROP TABLE :"lab".acct;'):])
    labels.append(['pages',4,'',0])
    return setup,initial+'\n--WIRE--\n'+'\n'.join(wire)+'\n--WIRE--\n'+tail,labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'horizon-pairpq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        first,middle,last=probe.split('--WIRE--\\n')
        try:
            raw=sql(first)+run([exe],middle,timeout=125)+sql(last)
        finally:
            for name in ('horizon_probe','horizon_probe_later'):
                if sql(f"SELECT 1 FROM pg_prepared_xacts WHERE gid='{name}' AND database='trial' AND owner='lab';").strip():
                    sql(f"ROLLBACK PREPARED '{name}';")""")
    env=dict(vars(t));exec(src,env);env['guest'](jobs,render)
def cases():
    assert CLIENT==json.loads(Path(__file__).with_name('horizon_pairpq.json').read_bytes()) and pq.fingerprint()==CLIENT['source']
    for tag,x in t.cases('horizon_clock',jobs,render):
        q=x['params']
        for part in x['parts']:
            v=part['v'];pages=[];plans={};rr={(a,k):[]for a in MODES for k in ('alpha','bravo')}
            for (typ,arm,key,j),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if typ=='pages':pages.append(z)
                if typ=='post':
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    plans[arm,key]=path,b,z['Node Type']
                if typ in ('prime','wire'):
                    assert z['ns']>0 and z['n']==1
                    if typ=='wire'and j>=0:rr[arm,key].append(z['ns']/1000)
                if typ=='clock':assert z=={k:[0,2*(q['warm']+q['runs']+1)]for k in MODES}
            assert pages[-1]==pages[-2] and len(pages)==5
            assert all(len(r)==q['runs'] for r in rr.values())
            yield tag,q,v,plans,rr
def report(xs):
    for tag,q,v,z,rr in xs:
        print(tag,v,[(k,z[k][1],round(median(r),1))for k,r in rr.items()])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
