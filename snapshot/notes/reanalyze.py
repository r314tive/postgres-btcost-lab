"""Repeat analysis on the same table. Stock costing in both binaries."""
import sys,json,hashlib,gzip,statistics
from pathlib import Path
if __package__:
    from . import twoval
else:
    import twoval
ROOT=Path(__file__).resolve().parents[1]
def fixture():
    p=next(p for tag,b,p in twoval.jobs() if tag=='shadow-100-00')
    load,_=twoval.render(p)
    return load
ORDER=['base','twoval','twoval','base']
STEP=r"""SELECT clock_timestamp()::text AS before \gset
ANALYZE t(a,s);
SELECT round(extract(epoch from (clock_timestamp()-:'before'::timestamptz))*1000000) AS elapsed \gset
SELECT json_build_object('us',:'elapsed'::bigint,'cols',json_agg(row_to_json(c))) FROM
 (SELECT attname,avg_width,n_distinct,most_common_freqs,correlation FROM pg_stats
  WHERE tablename='t' AND attname IN ('a','s') ORDER BY attname)c;
SELECT id FROM t WHERE a=:'qa' AND id=1 \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) SELECT id FROM t WHERE a=:'qa' AND id=1;
"""
START=r"""SET plan_cache_mode=force_custom_plan;
SET random_page_cost=4;
SELECT a AS qa FROM t WHERE id=1 \gset
"""
PHYS="""SELECT json_agg(row_to_json(c)) FROM
 (SELECT relname,relfilenode,relpages,relallvisible,reltuples,pg_relation_size(oid) AS bytes
  FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','i') ORDER BY 1)c;"""
def guest():
    raw=Path('guest.py').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    s=raw.decode().split('def measure():')[0]+r'''
assert block==32 and time.time()<DEAD-600
lock=(HOME/'in-use').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
rec=dict(setup=fixture(),start=START,step=STEP,physical_query=PHYS,block=block,parts=[],
         patch=hashlib.sha256((HOME/'twoval.patch').read_bytes()).hexdigest())
try:
    start('base')
    discard()
    run(['createdb','trial'])
    sql(rec['setup'])
    sql("CHECKPOINT;")
    for v in ORDER:
        start(v)
        part=dict(v=v,sha256=hashlib.sha256((H/'bins'/v).read_bytes()).hexdigest(),
                  before=json.loads(sql(PHYS)),series=[])
        output=sql(START+STEP*12)
        decoder=json.JSONDecoder()
        for i in range(12):
            output=output.lstrip()
            a,j=decoder.raw_decode(output)
            output=output[j:].lstrip()
            plan,j=decoder.raw_decode(output)
            output=output[j:]
            assert plan[0]['Plan']['Actual Rows']==1
            part['series'].append(dict(a,raw=plan[0]))
        assert not output.strip()
        part['after']=json.loads(sql(PHYS))
        rec['parts'].append(part)
    discard()
finally:
    stop()
print(base64.b64encode(gzip.compress(json.dumps(rec,separators=(',',':')).encode(),mtime=0)).decode())
'''
    exec(compile(s,'guest.py','exec'),dict(__name__='__main__',fixture=fixture,START=START,STEP=STEP,ORDER=ORDER,PHYS=PHYS))
def audit():
    import protocol
    x=json.loads(gzip.decompress((ROOT/'evidence/reanalyze.json.gz').read_bytes()))
    assert x['setup']==fixture() and x['step']==STEP and x['start']==START and x['physical_query']==PHYS
    assert x['patch']==hashlib.sha256((ROOT/'twoval.patch').read_bytes()).hexdigest()
    assert [p['v'] for p in x['parts']]==ORDER
    groups={}
    times={}
    for part in x['parts']:
        v=part['v']
        assert part['before']==part['after']==x['parts'][0]['before']
        assert len(part['series'])==12
        if v=='twoval':assert part['sha256'].encode() in (ROOT/'checks/twoval-32-FAIL.txt').read_bytes()
        for step in part['series']:
            a,s=step['cols']
            assert a['attname']=='a' and s['attname']=='s'
            assert s['n_distinct'] in (2,3)
            if v=='twoval' and s['n_distinct']==2:
                for k in ('n_distinct','most_common_freqs','correlation'):assert a[k]==s[k]
            else:assert a['n_distinct']==-1
            z=protocol.measure(step['raw'])
            key=(v,s['n_distinct'],a['n_distinct'],z['path'],z['b'])
            groups[key]=groups.get(key,0)+1
            times.setdefault(v,[]).append(step['us'])
    print(groups)
    assert groups=={('base',3,-1,'t_a',3855):16,('base',2,-1,'t_a',3855):8,
                    ('twoval',2,2,'t_by_id',50):9,('twoval',3,-1,'t_a',3855):15}
    print('median microseconds including psql exchange',{v:statistics.median(t) for v,t in times.items()})
if __name__=='__main__':
    if '--guest' in sys.argv:guest()
    else:audit()
