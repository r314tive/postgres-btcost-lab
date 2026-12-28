"""Parameterized branch selection in stock SQL. All lookups run under one snapshot."""
import sys,random,statistics,math
from fractions import Fraction
from collections import defaultdict,Counter
if __package__:
    from . import triallab as t
else:
    import triallab as t
NAMES=['base','mixfast']
FREQ=[5400,2700,900,250,64,20,4,1,1]
ACTIONS=['generic','custom','split','route','counted','probe','key','id','seq']
AUX="""WITH cfg AS (
 SELECT greatest(2,ceil(least(2*s.n_distinct+3,sqrt(2.0::float8)*ix.relpages)))::int AS cut,
        h.reltuples AS n
 FROM pg_class ix,pg_class h,pg_stats s
 WHERE ix.oid='t_by_id'::regclass AND h.oid='t'::regclass AND s.schemaname='public'
 AND s.tablename='t' AND s.attname='tenant_id' AND NOT s.inherited
), freq AS (
 SELECT m.*,c.* FROM pg_stats s CROSS JOIN cfg c CROSS JOIN LATERAL
 unnest(s.most_common_vals::text::text[],s.most_common_freqs) WITH ORDINALITY AS m(k,p,pos)
 WHERE s.schemaname='public' AND s.tablename='t' AND s.attname='a' AND NOT s.inherited
)
SELECT min(cut) AS cut,max(k) FILTER(WHERE pos=1) AS hot,
       coalesce(array_agg(k ORDER BY pos) FILTER(WHERE p*n>=cut),'{}'::text[]) AS hotset
FROM freq"""
def jobs():
    for b,w,k,rpc in [(8,48,1,4),(32,320,30,4),(8,1000,180,4),(8,320,300,1.1)]:
        for mode,visible in [('fresh',True),('stale',True),('stale',False)]:
            tag=f'b{b}-w{w}-k{k}-{mode}-v{int(visible)}'
            order=NAMES.copy()
            random.Random('routing-'+tag).shuffle(order)
            yield tag,dict(tag=tag,block=b,width=w,tenants=k,rpc=rpc,visible=visible,mode=mode,order=order,reps=2)
def fixture(p):
    w,k=p['width'],p['tenants']
    ranges=' '.join(f'WHEN i<={sum(FREQ[:j+1])} THEN {j}' for j in range(len(FREQ)))
    first='ANALYZE t;' if p['mode']=='stale' else ''
    final='ANALYZE t;' if p['mode']=='fresh' else ''
    vac='VACUUM t;' if p['visible'] else ''
    return rf"""SET synchronous_commit=on;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
SELECT setseed(.347) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%{k},
    rpad(lpad((CASE {ranges} ELSE i END)::text,6,'0'),{w},'q'),repeat('x',980)
    FROM generate_series(1,18000) i ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
{first}
INSERT INTO t SELECT i,1+(i-1)%{k}, rpad('000008',{w},'q'),repeat('x',980)
    FROM generate_series(18001,24000) i;
{vac}
{final}
SELECT 1 / ((count(*)=24000 AND count(DISTINCT id)=24000 AND count(DISTINCT tenant_id)={k}
 AND min(octet_length(a))={w} AND max(octet_length(a))={w}
 AND count(*) FILTER(WHERE left(a,6)='000008')=6001)::int) AS verified FROM t \gset
"""
def keys(p):
    rows=[(f'g{j}',1+sum(FREQ[:j]),num) for j,num in enumerate(FREQ)]
    rows[-1]=('added',18001,6001)
    return rows+[('absent',24000,0)]
def statement(action):
    std="SELECT id FROM t WHERE a=$1 AND id=$2"
    byid="SELECT id FROM (SELECT id,a FROM t WHERE id=$2 OFFSET 0) h WHERE a=$1"
    bykey="SELECT id FROM (SELECT id FROM t WHERE a=$1 OFFSET 0) l WHERE id=$2"
    if action=='id':return byid
    if action=='key':return bykey
    if action=='split':
        return "SELECT id FROM t WHERE $1=:'hot'::text AND a=:'hot'::text AND id=$2 UNION ALL "+std+" AND $1<>:'hot'::text"
    if action=='route':
        return byid+" AND $1=ANY(:'hotset'::text[]) UNION ALL "+bykey+" AND $1<>ALL(:'hotset'::text[])"
    if action=='probe':
        return ("WITH gate AS MATERIALIZED (SELECT EXISTS(SELECT 1 FROM t WHERE a=$1 OFFSET (:cut - 1) LIMIT 1) AS use_id) "
               +byid+" AND (SELECT use_id FROM gate) UNION ALL "+bykey+" AND NOT (SELECT use_id FROM gate)")
    if action=='counted':
        return ("WITH sample AS MATERIALIZED (SELECT id FROM t WHERE a=$1 LIMIT :cut), "
                "gate AS MATERIALIZED (SELECT count(*)=:cut AS use_id FROM sample) "
               +byid+" AND (SELECT use_id FROM gate) UNION ALL SELECT id FROM sample WHERE id=$2 AND NOT (SELECT use_id FROM gate)")
    return std
def render(p):
    load=fixture(p)
    lines=[f"SET random_page_cost = {p['rpc']};",AUX+r" \gset"]
    labels=[]
    for name,i,n in keys(p):
        if n>0:
            lines.append(rf"SELECT a AS k_{name} FROM t WHERE id={i} \gset")
            lines.append(rf"SELECT 1/((count(*)={n})::int) AS ok FROM t WHERE a=:'k_{name}' \gset")
    for action in ACTIONS:
        lines+=['BEGIN;',f"SET LOCAL plan_cache_mode = force_{'custom' if action=='custom' else 'generic'}_plan;"]
        if action=='seq':
            lines+=['SET LOCAL enable_indexscan=off;','SET LOCAL enable_indexonlyscan=off;','SET LOCAL enable_bitmapscan=off;']
        lines+=['PREPARE probe(text,bigint) AS '+statement(action)+';']
        for name,i,n in keys(p):
            k=f":'k_{name}'" if n else "'missing'"
            cmd=f'EXECUTE probe({k},{i})'
            lines.append(cmd+r" \g /dev/null")
            for rep in range(p['reps']):
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+cmd+';')
                labels.append([action,name,rep])
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load,'\n'.join(lines)+'\n',labels
def summarize(x):
    p=x['params']
    assert x['aux_query']==AUX
    phys={r['relname']:r for r in x['physical']}
    assert phys['t']['reltuples']==(24000 if p['visible'] else 18000)
    assert phys['t']['relallvisible']==(phys['t']['relpages'] if p['visible'] else 0)
    cut=x['aux']['cut']
    assert cut==math.ceil(min(2*p['tenants']+3,math.sqrt(2)*phys['t_by_id']['relpages']))
    hotset={int(s[:6]) for s in x['aux']['hotset']}
    assert (8 in hotset)==(p['mode']=='fresh')
    freqs={k:n for k,i,n in keys(p)}
    z={}
    for part in x['parts']:
        v=part['v']
        seen=defaultdict(list)
        for (action,key,rep),doc in zip(x['labels'],part['plans']):
            path,b,rows=t.metric(doc)
            assert rows==int(freqs[key]>0) and b>0,(action,key,path,rows,b)
            ns=list(t.nodes(doc['Plan']))
            active=[n['Index Name'] for n in ns if 'Index Name' in n and n['Actual Loops']>0]
            if action=='seq':assert path=='seq'
            if action=='probe':
                assert ('t_by_id' in active)==(freqs[key]>=cut),(action,key,active,cut)
            if action=='route':
                assert ('t_by_id' in active)==(key!='absent' and (8 if key=='added' else int(key[1:])) in hotset),(key,active)
            seen[(action,key)].append((b,tuple(active),doc['Execution Time']))
        z[v]={}
        for key in freqs:
            best=min(seen[a,key][0][0] for a in ('key','id','seq'))
            z[v][key]={}
            for a in ACTIONS:
                ys=seen[a,key]
                assert len({(i[0],i[1]) for i in ys})==1,(a,key,ys)
                b=ys[0][0]
                z[v][key][a]=dict(b=b,path=ys[0][1],best=best,r=Fraction(b,best),ms=statistics.median(i[2] for i in ys))
    return z
def cases():
    for tag,x in t.cases('routing',jobs,render):yield tag,x,summarize(x)
def audit():
    rows=list(cases())
    for v in NAMES:
        for a in ACTIONS[:6]:
            obs=[(tag,k,q[a]) for tag,x,z in rows for k,q in z[v].items()]
            print(v,a,len(obs),sum(y['b'] for tag,k,y in obs),max((y['r'],tag,k) for tag,k,y in obs),round(sum(y['ms'] for tag,k,y in obs),3))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,AUX)
    else:audit()
