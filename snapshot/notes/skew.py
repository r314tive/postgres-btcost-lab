"""Wide plain text at two frequencies. Replay all alternatives for both keys."""
from pathlib import Path
import sys,json,hashlib,gzip,math
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[1]
if '--guest' not in sys.argv:sys.path.insert(0,str(ROOT))
NAMES=['base','tail','footprint','locality']
INDEXES=('t_a','t_u','t_x','t_by_id')
def jobs():
    for b in (32,8):
        for w in (1090,1008):
            for mode in ('custom','generic'):
                for k in (1,128):
                    p=dict(family='skew',n=15000,rare=1,tenants=k,width=w,seed=.442,mode=mode,rpc=4)
                    yield f'b{b}-w{w}-{mode[0]}-k{k}-r1',b,p
        for r in (30,7500):
            for k in (16,128):
                p=dict(family='skew',n=15000,rare=r,tenants=k,width=1090,seed=.442,mode='generic',rpc=4)
                yield f'b{b}-w1090-g-k{k}-r{r}',b,p
def render(p):
    n,r,k,w=p['n'],p['rare'],p['tenants'],p['width']
    assert 5000<=n<=100000 and 1<=r<=n//2 and 1<=k<=n//4 and 950<=w<=1160
    assert p['mode'] in ('custom','generic') and 0<=p['seed']<=1 and p['rpc'] in (4,1.1)
    load=rf"""CREATE TABLE t(id bigint,tenant_id int,a text,b text,c text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER a SET STORAGE PLAIN,ALTER b SET STORAGE PLAIN,ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t(a,b,c);
CREATE INDEX t_x ON t(tenant_id,a);
CREATE INDEX t_a ON t(a);
SELECT setseed({p['seed']}) \g /dev/null
CREATE TEMP TABLE ids AS SELECT i,row_number() OVER (ORDER BY random(),i) AS pos FROM generate_series(1,{n}) AS g(i);
INSERT INTO t
SELECT i,CASE WHEN i IN (1,{n}) THEN 1 ELSE 1+(i-1)%{k} END,
       CASE WHEN i<={n-r} THEN 'A0'||left(repeat(md5('0'),36),{w-2}) ELSE 'A1'||left(repeat(md5('1'),36),{w-2}) END,
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM ids ORDER BY pos;
DROP TABLE ids;
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (ANALYZE) t;
SELECT 1 / ((count(*)={n} AND count(distinct tenant_id)={k} AND count(distinct a)=2 AND min(octet_length(a))={w}
    AND max(octet_length(a))={w} AND count(*) FILTER(WHERE left(a,2)='A1')={r})::integer) AS verified FROM t \gset
"""
    lines=[f"SET random_page_cost = {p['rpc']};",f"SET plan_cache_mode = force_{p['mode']}_plan;"]
    keys=(('common',1),('rare',n))
    for label,i in keys:
        lines.append(rf"SELECT a,b,c FROM t WHERE id={i} \gset {label}_")
    for kind in ('prefix','residual','full'):
        full=kind=='full'
        types='text,text,text' if full else 'text,bigint'
        clause={'prefix':'a=$1 AND id=$2','residual':'a=$1 AND id+0=$2','full':'a=$1 AND b=$2 AND c=$3'}[kind]
        actions=INDEXES if kind=='prefix' else INDEXES[:3]
        for keep in ('auto',*actions,'seq'):
            lines.append('BEGIN;')
            if keep=='seq':
                lines+=['SET LOCAL enable_indexscan=off;','SET LOCAL enable_indexonlyscan=off;','SET LOCAL enable_bitmapscan=off;']
            elif keep!='auto':
                lines+=['DROP INDEX '+', '.join(i for i in INDEXES if i!=keep)+';','SET LOCAL enable_seqscan=off;']
            lines.append(f'PREPARE sk({types}) AS SELECT id FROM t WHERE {clause};')
            for label,i in keys:
                args=f":'{label}_a',"+(f":'{label}_b',:'{label}_c'" if full else str(i))
                cmd=f'EXECUTE sk({args})'
                name=kind+'_'+label+('' if keep=='auto' else '_force_'+keep)
                lines+=[rf"{cmd} \gset got_",rf"SELECT 1/((:'got_id'::bigint={i})::int) AS verified \gset",
                        rf'\echo CASE {name}',f'EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) {cmd};']
            lines+=['DEALLOCATE sk;','ROLLBACK;']
    return load,'\n'.join(lines)+'\n'
def guest_run(analyzer=None):
    raw=Path('guest.py').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    s=raw.decode()
    def change(a,b):
        nonlocal s
        assert s.count(a)==1
        s=s.replace(a,b)
    change('load,probe=pieces(p)','load,probe=render(p)')
    change("expected=6 if p['family']=='versions' else 13 if p['extra'] else 10","expected=32")
    change('tablename,attname,n_distinct,avg_width,correlation','tablename,attname,n_distinct,avg_width,correlation,null_frac,most_common_freqs,cardinality(histogram_bounds) AS histogram_entries')
    change("    counts=sql(",'''    catalog=sql("""SELECT json_agg(row_to_json(c)) FROM
    (SELECT a.attname,s.stakind1,s.stakind2,s.stakind3,s.stakind4,s.stakind5 FROM pg_statistic s JOIN pg_attribute a
     ON a.attrelid=s.starelid AND a.attnum=s.staattnum WHERE s.starelid='t'::regclass ORDER BY 1)c;""")
    counts=sql(''')
    change("'pin':int(counts)","'catalog':json.loads(catalog),'pin':int(counts)")
    if analyzer is not None:
        assert analyzer in ('twoval','widecap','wideall','heavy')
        change("    start('base')","    start("+repr(analyzer)+")")
        change("    record={'block':block", """    record={'analyzer':{'version':'twoval',
        'sha256':hashlib.sha256((H/'bins'/'twoval').read_bytes()).hexdigest(),
        'patch':hashlib.sha256((HOME/'twoval.patch').read_bytes()).hexdigest()},'block':block""".replace('twoval',analyzer))
    exec(compile(s,'guest.py','exec'),{'__name__':'__main__','render':render})
def score(rec):
    import protocol
    z={}
    for v,plans in rec['plans'].items():
        assert len(plans)==32
        for k,raw in plans.items():
            if '_force_' in k:continue
            a=protocol.measure(raw)
            forced={i.split('_force_')[1]:protocol.measure(y) for i,y in plans.items() if i.startswith(k+'_force_')}
            assert all(y['path']==('Seq Scan' if i=='seq' else i) for i,y in forced.items()),(v,k,forced)
            path='seq' if a['path']=='Seq Scan' else a['path']
            b={i:y['b'] for i,y in forced.items()}
            z.setdefault(k,{})[v]=dict(a,path=path,forced=b,regret=Fraction(a['b'],min(a['b'],*b.values())),match=a['b']==b.get(path))
    return z
def cases(names=NAMES,prefix='skew-',gen=jobs,renderer=render):
    for tag,b,p in gen():
        x=json.loads(gzip.decompress((ROOT/'evidence'/(prefix+tag+'.json.gz')).read_bytes()))
        vs=x['order']
        assert set(vs)==set(names) and list(x['plans'])==vs and x['params']==p and x['block']==b
        assert x['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        assert x['pin']==0 and (x['setup'],x['probe'])==renderer(p)
        yield tag,x,score(x)
def audit(names=NAMES,prefix='skew-',gen=jobs,renderer=render):
    rows=[]
    issues=[]
    unmatched=[]
    distinct_minima=[]
    for tag,x,z in cases(names,prefix,gen,renderer):
        for k,q in z.items():
            if not all(y['match'] for y in q.values()):unmatched.append((tag,k))
            if len({min(y['forced'].values()) for y in q.values()})!=1:distinct_minima.append((tag,k))
            if not all(y['match'] for y in q.values()) or len({tuple(sorted(y['forced'].items())) for y in q.values()})>1:
                issues.append((tag,k))
        rows.append((tag,z))
        a=next(j for j in x['stats'] if j['attname']=='a')
        print(tag,a['n_distinct'],[(k,[q[v]['b'] for v in names]) for k,q in z.items()])
    for k in rows[0][1]:
        for v in names:
            r=[(z[k][v]['regret'],Fraction(z[k][v]['b'],z[k]['base']['b']),tag) for tag,z in rows]
            print(k,v,'max R',max(r),'max to base',max(x[1] for x in r))
    print('issues',len(issues),'auto differs from own control',len(unmatched),'different forced minima',len(distinct_minima))
    assert not unmatched and not distinct_minima
if __name__=='__main__':
    if '--guest' in sys.argv:guest_run()
    else:audit()
