"""Self-contained psql demonstrator with only session-local objects."""
import sys,re
from pathlib import Path
if __package__:from . import tid_only as s
else:import tid_only as s
t=s.t
NAMES=s.NAMES
def jobs():
    for b in (8,32):
        tag=f'minimal-b{b}'
        yield tag,dict(tag=tag,block=b,order=NAMES)
def section(b):
    group='only-b8-d1' if b==8 else 'boundary-b32-d3'
    seq=sorted([q for tag,q in s.jobs()if q['group']==group],key=lambda q:q['extra'])
    k=4 if b==8 else 3
    lines=[]
    for q in seq:
        tbl='lab_onecell_'+str(q['actual'])
        idx=tbl+'_i'
        src=s.render(q)[0]
        insert=src[src.index('WITH gen AS'):src.index('REINDEX TABLE t;')]
        insert=insert.replace('INSERT INTO t SELECT','INSERT INTO '+tbl+' SELECT')
        code=s.hp.p.ID+43*(q['offsets'][k-1]+k)
        lines.append(f"""
-- {q['n']} rows. Only the tenant of the last generated id differs.
CREATE TEMP TABLE {tbl}(id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE {tbl} ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
{insert}CREATE INDEX {tbl}_a ON {tbl}(a);
CREATE INDEX {idx} ON {tbl}(tenant_id,id);
ALTER TABLE {tbl} ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) {tbl};
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'rows',count(*),'K',count(DISTINCT tenant_id),
    'P',(SELECT relpages FROM pg_class WHERE oid='pg_temp.{idx}'::regclass)))) FROM {tbl};

-- Unconstrained choice. Same answer in both tables.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT id FROM {tbl} WHERE a=rpad('s{k:07d}',{q['width']},'x') AND id={code}::bigint;
-- Observe the competing index separately, without the residual filter.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT a FROM {tbl} WHERE id={code}::bigint;
""")
    return ''.join(lines)
def script():
    return r"""\set ON_ERROR_STOP on
-- Run once in a fresh psql session outside a transaction on a scratch database.
-- PostgreSQL 20devel 9a96fa1fb5bb, default CPU costs, C collation, 8 or 32 KiB.
-- Does not need extensions or a patched server. Only temporary tables.
SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
SET work_mem='16MB';
SET random_page_cost=4;
SET seq_page_cost=1;
SELECT current_setting('block_size')::int=8192 AS b8,
       current_setting('block_size')::int=32768 AS b32 \gset
\if :b8
"""+section(8)+"\\elif :b32\n"+section(32)+r"""\else
\echo 'Requires 8192 or 32768 bytes per block'
\endif
"""
def render(q):
    setup='CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n'
    return setup,script(),[[i,a]for i in (0,1)for a in ('shape','native','i')]
def cases():
    assert (Path(__file__).parent/'tid-repro.sql').read_bytes()==script().encode()
    for tag,x in t.cases('tid_sql',jobs,render):
        for part in x['parts']:
            plans=part['plans']
            expect=['_i','_a']if part['v']=='base'else['_a','_a']
            signature=[]
            for j in (0,3):
                info,native,idx=[r['Plan']for r in plans[j:j+3]]
                assert info['K']==info['P']-1+j//3 and native['Actual Rows']==idx['Actual Rows']==1
                assert idx['Index Name'].endswith('_i')
                assert native['Index Name'].endswith(expect[j//3])
                signature.append((idx['Index Searches'],idx['Local Hit Blocks']+idx['Local Read Blocks']))
                print(tag,part['v'],info,native['Index Name'],native['Total Cost'],idx['Total Cost'],idx.get('Index Searches'),idx['Local Hit Blocks']+idx['Local Read Blocks'])
            assert signature==([(86,213)]*2 if x['params']['block']==8 else [(48,97)]*2)
        yield tag,x
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:list(cases())
