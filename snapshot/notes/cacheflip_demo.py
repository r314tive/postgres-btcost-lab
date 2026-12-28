"""Show the automatic choice after a permutation, stock and prototype."""
from pathlib import Path
import sys
if __package__:from . import cacheflip_test as m
else:import cacheflip_test as m
c=m.c
t=c.t
NAMES=['base','btvalue']
def jobs():
    for b in (8,32):
        tag=f'auto-b{b}'
        yield tag,dict(tag=tag,block=b,order=NAMES)
def section(b):
    tag='flip-b8-d3-x1' if b==8 else 'flip-b32-d5-x1'
    q=next(q for t,q in m.jobs()if t==tag)
    sql=m.g.fixture(q)
    ins=sql[sql.index('WITH gen AS'):sql.index('REINDEX TABLE t;')]
    ins=ins.replace('INSERT INTO t SELECT','INSERT INTO lab_flip SELECT')
    setup=f"""
-- {tag}. Create once in this session, then use two independent statements.
CREATE TEMP TABLE lab_flip (id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_flip ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
{ins}CREATE INDEX lab_flip_a ON lab_flip(a);
CREATE INDEX lab_flip_i ON lab_flip(tenant_id,id);
ALTER TABLE lab_flip ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_flip;
"""
    def execute(k):
        code=c.hp.p.ID+43*(q['offsets'][k-1]+k)
        return f"EXECUTE probe(rpad('s{k:07d}',{q['width']},'x'), {code}::bigint)"
    for lead in c.PFX:
        keys=c.seq(q,'rich',lead)
        setup+=f"""
-- {lead} first. The same 32 calls follow the first ten in both runs.
PREPARE probe(text,bigint) AS SELECT id FROM lab_flip WHERE a=$1 AND id=$2;
"""
        for pos,k in enumerate(keys,1):
            setup+=execute(k)+" \\gset\n"
            if pos in (10,42):
                setup+=c.META.replace("'C',custom",f"'prefix','{lead}','executions',{pos},'C',custom")+'\n'
        setup+="-- One additional diagnostic call with the largest key.\n"
        setup+="EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)\n"+execute(8)+";\nDEALLOCATE probe;\n"
    return setup
def script():
    return r"""\set ON_ERROR_STOP on
-- Use a fresh psql connection to a scratch DB, outside a transaction.
-- PostgreSQL 20devel 9a96fa1fb5bb, default CPU costs, stock auto policy.
-- Temporary table only, no extensions. Every EXECUTE must return one row.
SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
SET work_mem='16MB';
SET random_page_cost=4;
SET seq_page_cost=1;
SET plan_cache_mode=auto;
SELECT current_setting('block_size')::int=8192 AS b8,
       current_setting('block_size')::int=32768 AS b32 \gset
\if :b8
"""+section(8)+"\\elif :b32\n"+section(32)+r"""\else
\echo 'Requires 8192 or 32768 bytes per block'
\endif
"""
def render(q):
    setup='CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n'
    return setup,script(),[[a,i]for a in c.PFX for i in (10,42,43)]
def cases():
    assert (Path(__file__).parent/'cacheflip-repro.sql').read_bytes()==script().encode()
    for tag,x in t.cases('cacheflip_demo',jobs,render):
        for part in x['parts']:
            v=part['v'];b=x['params']['block']
            expect={8:{'base':[42,5],'btvalue':[42,33]},32:{'base':[8,5],'btvalue':[38,33]}}
            for i,lead in enumerate(c.PFX):
                u,w,plan=[r['Plan']for r in part['plans'][i*3:i*3+3]]
                assert u['C']+u['G']==10 and w['C']+w['G']==42 and w['prefix']==u['prefix']==lead
                assert w['C']==expect[b][v][i] and plan['Actual Rows']==1
                print(tag,v,lead,u['C'],w['C'],plan['Node Type'],plan.get('Index Name'),plan['Total Cost'])
        yield tag,x
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:list(cases())
