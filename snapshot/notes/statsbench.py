"""Repeat five ANALYZE implementations on unchanged heaps. The planner is always stock."""
import json,gzip,sys,hashlib,random,statistics
from pathlib import Path
if __package__:
    from . import reanalyze as prev
else:
    import reanalyze as prev
ROOT=Path(__file__).resolve().parents[1]
NAMES=['base','twoval','heavy','wideall','widecap']
PHYS=prev.PHYS
START=prev.START
STEP=r"""SELECT clock_timestamp()::text AS before \gset
ANALYZE t(a,s);
SELECT round(extract(epoch from (clock_timestamp()-:'before'::timestamptz))*1000000) AS elapsed \gset
SELECT json_build_object('us',:'elapsed'::bigint,'cols',json_agg(row_to_json(c))) FROM
 (SELECT p.attname,p.avg_width,p.n_distinct,p.most_common_freqs[1:4] AS top4,
         p.correlation,coalesce(cardinality(p.most_common_freqs),0) AS mcv,
         coalesce(cardinality(p.histogram_bounds),0) AS hist,
         coalesce(pg_column_size(t.stavalues1),0)+coalesce(pg_column_size(t.stavalues2),0)+
         coalesce(pg_column_size(t.stavalues3),0)+coalesce(pg_column_size(t.stavalues4),0)+
         coalesce(pg_column_size(t.stavalues5),0) AS stored
 FROM pg_stats p JOIN pg_attribute a ON a.attrelid='public.t'::regclass AND a.attname=p.attname
 JOIN pg_statistic t ON t.starelid=a.attrelid AND t.staattnum=a.attnum AND NOT t.stainherit
 WHERE p.schemaname='public' AND p.tablename='t' AND NOT p.inherited AND p.attname IN ('a','s') ORDER BY 1)c;
SELECT id FROM t WHERE a=:'qa' AND id=1 \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) SELECT id FROM t WHERE a=:'qa' AND id=1;
"""
def jobs():
    # tag, block, rows, payload, per-pass analyses, statistics target of s
    for tag,n,w,r,t in [
        ('third',50000,1090,12,100),('half',50000,1090,12,100),
        ('pair109',50000,1090,3,109),('pair110',50000,1090,3,110),
        ('order1',12000,1090,2,100),('order2',12000,1090,2,100),
        ('packed',600,2044,2,100),('random',600,2044,2,100),
        ('long',600,2045,2,100),('narrow',600,1020,2,100),
        ('short',600,1021,2,100),('unique',24000,1090,3,100),
        ('late',24000,1090,3,100),('uniform',24000,1090,3,100)]:
        order=NAMES.copy()
        random.Random('sample-'+tag).shuffle(order)
        yield tag,dict(tag=tag,n=n,width=w,reps=r,target=t,block=32,order=order+order[::-1])
def fixture(p):
    t,n,w=p['tag'],p['n'],p['width']
    if t=='third':return prev.fixture()
    if t in ('order1','order2'):
        seq='ABXABYZPQAAA' if t=='order1' else 'XYZPQAAAAABB'
        assert len(seq)==12 and seq.count('A')==5 and seq.count('B')==2
        g=f"ascii(substr('{seq}',1+(i-1)/1000,1))"
    elif t=='half':g="greatest(i-25000,0)"
    elif t in ('pair109','pair110'):g="(i-1)/25000"
    elif t in ('unique','late'):g="i"
    elif t=='uniform':g="(i-1)%64"
    else:g="CASE WHEN i<=301 THEN 0 WHEN i<=499 THEN 1+(i-302)/2 ELSE i-400 END"
    body=f"rpad(s,{w},'x')"
    if t=='late':body=f"lpad(s,{w},'x')"
    if t=='random':body=f"s||left((SELECT string_agg(md5(s||'/'||j::text),'' ORDER BY j) FROM generate_series(1,64) j),{w-6})"
    order="i" if t.startswith('order') else "random(), i"
    return rf"""SET synchronous_commit=on;
CREATE TABLE t(id bigint,tenant_id int,a text,s text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN s SET STATISTICS {p['target']};
SELECT setseed(0.362) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%120,{body},s
 FROM (SELECT i,lpad(({g})::text,6,'0') s FROM generate_series(1,{n}) i) q ORDER BY {order};
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (ANALYZE) t;
SELECT 1 / ((count(*)={n} AND count(distinct a)=count(distinct s)
  AND min(octet_length(a))={w} AND max(octet_length(a))={w})::int) AS verified FROM t \gset
"""
def guest(jobs=jobs,versions=NAMES,fixture=fixture,step=STEP,extra=False):
    raw=Path('guest.py').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    s=raw.decode().split('def measure():')[0]+r'''
assert block==32 and time.time()<DEAD-600
p=args['params']
assert p==dict(jobs())[p['tag']]
lock=(HOME/'in-use').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
rec=dict(params=p,setup=fixture(p),start=START,step=STEP,physical_query=PHYS,parts=[],
         patches={v:hashlib.sha256((HOME/(v+'.patch')).read_bytes()).hexdigest() for v in NAMES if v!='base'})
try:
    setup()
    start('base')
    discard()
    run(['createdb','trial'])
    sql(rec['setup'])
    sql("CHECKPOINT;")
    for v in p['order']:
        start(v)
        part=dict(v=v,sha256=hashlib.sha256((H/'bins'/v).read_bytes()).hexdigest(),
                  before=json.loads(sql(PHYS)),series=[])
        output=sql(START+STEP*p['reps'])
        decoder=json.JSONDecoder()
        for i in range(p['reps']):
            output=output.lstrip()
            a,j=decoder.raw_decode(output)
            output=output[j:].lstrip()
            plan,j=decoder.raw_decode(output)
            output=output[j:]
            assert plan[0]['Plan']['Actual Rows']==1
            part['series'].append(dict(a,raw=plan[0]))
            if extra:
                output=output.lstrip()
                estimate,j=decoder.raw_decode(output)
                output=output[j:]
                part['series'][-1]['estimate']=estimate[0]
        assert not output.strip()
        part['after']=json.loads(sql(PHYS))
        rec['parts'].append(part)
    discard()
finally:
    stop()
print(base64.b64encode(gzip.compress(json.dumps(rec,separators=(',',':')).encode(),mtime=0)).decode())
'''
    exec(compile(s,'guest.py','exec'),dict(__name__='__main__',fixture=fixture,jobs=jobs,NAMES=versions,START=START,STEP=step,PHYS=PHYS,extra=extra))
def cases(jobs=jobs,NAMES=NAMES,fixture=fixture,STEP=STEP,prefix='statsbench'):
    import protocol
    for tag,p in jobs():
        x=json.loads(gzip.decompress((ROOT/'evidence'/(prefix+'-'+tag+'.json.gz')).read_bytes()))
        assert x['params']==p and x['setup']==fixture(p) and x['step']==STEP and x['start']==START and x['physical_query']==PHYS
        assert x['patches']=={v:hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in NAMES if v!='base'}
        assert [j['v'] for j in x['parts']]==p['order']
        groups={v:[] for v in NAMES}
        for part in x['parts']:
            v=part['v']
            assert part['before']==part['after']==x['parts'][0]['before']
            assert len(part['series'])==p['reps']
            check=(ROOT/'checks'/(v+'-32-FAIL.txt')).read_bytes()
            assert part['sha256'].encode() in check
            if v!='base':assert x['patches'][v].encode() in check
            for step in part['series']:
                a,s=step['cols']
                assert a['attname']=='a' and s['attname']=='s'
                if prefix=='statsbench':assert a['avg_width']==p['width']+4
                if prefix=='statsbench' and v=='widecap' and p['width']>1020:assert a['mcv']<=15 and a['hist']<=16
                if prefix=='statsbench' and v in ('wideall','widecap') and p['width']<=2044:
                    assert (a['n_distinct'],a['correlation'])==(s['n_distinct'],s['correlation']),(tag,v,a,s)
                z=protocol.measure(step['raw'])
                groups[v].append(dict(a=a,s=s,us=step['us'],path=z['path'],b=z['b'],estimate=step.get('estimate')))
        yield tag,p,groups
if __name__=='__main__':
    if '--guest' in sys.argv:guest()
    else:
        for tag,p,groups in cases():
            for v,rows in groups.items():
                print(tag,v,statistics.median(r['us'] for r in rows),sorted({r['b'] for r in rows}),sorted({(r['a']['mcv'],r['a']['hist'],r['a']['stored']) for r in rows})[:4])
