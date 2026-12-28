"""Replay standard wide queries and instrument the catalog immediately
before and after creating the competing index. Separate from frozen draws.
"""
import json,gzip,sys,inspect,random,re,hashlib
from pathlib import Path
from statistics import median
from collections import Counter,defaultdict
if __package__:from . import triallab as t,prefix_stress as g
else:import triallab as t,prefix_stress as g
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wide_sweep
NAMES=['base','project','btgrowam','btgrow','btprefix','btgroupam','btgrowidx','btadvance']
SEEN=[
 ('t001744',8,12000,19,.53407309,1020,4,True),
 ('t002439',8,40000,49,.40028144,978,1.1,False)]
def sample(tag,b,p,plate,vs=NAMES):
    order=vs.copy();random.Random(tag+'wide-replay').shuffle(order)
    return dict(tag=tag,block=b,p=p,plate=plate,reps=5,order=order)
def jobs():
    for tag,b,n,d,seed,w,rpc,vac in SEEN:
        p=dict(family='wide',n=n,distinct=d,seed=seed,width=w,layout='sorted',stats='stale',
               mode='custom',rpc=rpc,vacuum=vac,extra=False)
        yield tag,sample(tag,b,p,'replay')
    for tag,job in g.jobs():
        yield tag,sample(tag,job['block'],job['params'],'stress')
CAT="""SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stage','STAGE','files',(SELECT json_object_agg(relname,
   json_build_array(relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','i')))));
"""
AUX="""SELECT count(*) AS n,count(DISTINCT a) AS ndv,
       count(*) FILTER(WHERE a=(SELECT a FROM t WHERE id=least(12345,(SELECT count(*) FROM t)))) AS m,
       (SELECT json_build_object('d',n_distinct,'len',cardinality(most_common_freqs),
             'max',most_common_freqs[1],'hit',(SELECT a FROM t WHERE id=least(12345,(SELECT count(*) FROM t)))
             =ANY(most_common_vals::text::text[]))
        FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited) AS old
       FROM t"""
def make(q,sql):
    setup=sql[sql.index('SET random_page_cost'):sql.index('SELECT a AS qa')]
    query=sql[sql.index('SELECT a AS qa'):sql.index('DROP TABLE :"lab".t;')]
    lines=[setup[:setup.index('CREATE TABLE t')],CAT.replace('STAGE','before')]
    labels=[['meta','before']]
    for line in query.splitlines():
        if line.startswith(r'\echo CASE '):
            name=line.split()[2]
        elif line.startswith('EXPLAIN '):
            for i in range(q['reps']):
                lines.append(line)
                labels.append([name,i])
        else:
            lines.append(line)
            if line.startswith('CREATE INDEX t_by_id'):
                lines.append(CAT.replace('STAGE','after'))
                labels.append(['meta','after'])
    lines+=['DROP INDEX t_by_id;']
    return setup,'\n'.join(lines)+'\n',labels
def render(q):return make(q,wide_sweep.render(q['p']))
def run(jobs,render,aux=AUX):
    # The heap catalog estimates can change after CREATE INDEX. Validate
    # actual bytes and physical files separately from those estimates.
    src=inspect.getsource(t.guest)
    old='        assert json.loads(sql(PHYS))==rec[\'physical\']'
    new="""        after=json.loads(sql(PHYS))
        assert [(a['relfilenode'],a['bytes']) for a in after]==[(a['relfilenode'],a['bytes']) for a in rec['physical']]
        assert after[1:]==rec['physical'][1:]"""
    assert src.count(old)==1
    env=dict(vars(t));exec(src.replace(old,new),env)
    env['guest'](jobs,render,aux)
def cases(script='prefix_suite',jobs=jobs,render=render,aux=AUX):
    import protocol
    for tag,x in t.cases(script,jobs,render):
        q=x['params'];p=q['p'];f=defaultdict(list);meta={}
        assert x['aux_query']==aux and x['aux']['n']==p['n']
        for part in x['parts']:
            v=part['v']
            for (name,i),doc in zip(x['labels'],part['plans'],strict=True):
                if name=='meta':
                    a=doc['Plan'];assert a['stage']==i
                    meta[v,i]=a['files']
                else:
                    u=protocol.measure(doc)
                    if '_force_'in name:assert name.split('_force_')[1]==u['path']
                    f[v,name].append(u)
        assert len(meta)==len(q['order'])*2
        for key,rr in f.items():
            assert len(rr)==q['reps'] and len({(r['path'],r['cost'],r['b'])for r in rr})==1,(tag,key,rr)
        yield tag,x,f,meta
def report(xs,vs=NAMES):
    print(vs)
    for name in ['prefix','full','any1']:
        print(name,[sum(f[v,name][0]['b']for _,_,f,_ in xs)for v in vs])
    for tag,x,f,meta in xs:
        q=x['params'];v=q['order'][0]
        print(tag,x['aux']['m'],x['aux']['old'],meta[v,'before']['t'][:2],meta[v,'after']['t'][:2],
             [f[v,'prefix'][0]['path']for v in vs],[f[v,'prefix'][0]['b']for v in vs])
if __name__=='__main__':
    if '--guest'in sys.argv:run(jobs,render)
    else:report(list(cases()))
