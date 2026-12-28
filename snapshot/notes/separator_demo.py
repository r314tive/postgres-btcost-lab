"""One unchanged temporary heap. Two histories of the same index."""
import sys
from pathlib import Path
if __package__:from . import separator_wire as s
else:import separator_wire as s
NAMES=['base','btseproot']
def jobs():
    for b in (8,32):
        tag=f'packing-b{b}'
        yield tag,dict(tag=tag,block=b,order=NAMES)
def script():
    head=r"""\set ON_ERROR_STOP on
-- Use a fresh psql session on a scratch database outside a transaction.
-- PostgreSQL 20devel 9a96fa1fb5bb, default CPU costs. No extensions.
-- Only this session's temporary table and its index are changed.
SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
SET random_page_cost=4;
SET seq_page_cost=1;
SELECT current_setting('block_size')::int=8192 AS b8,
       current_setting('block_size')::int=32768 AS b32 \gset
\if :b8
  \set tenants 71
  \set rows_per_group 253
  \set other 91
\elif :b32
  \set tenants 17
  \set rows_per_group 895
  \set other 92
\else
  \echo 'Requires 8192 or 32768 bytes per block'
  \quit
\endif
CREATE TEMP TABLE lab_pack (id bigint NOT NULL, tenant_id integer NOT NULL, pad text);
ALTER TABLE lab_pack ALTER COLUMN pad SET STORAGE PLAIN;
INSERT INTO lab_pack
 SELECT 3100000019::bigint+43*i,1+(i-1)%:tenants,repeat('p',280)
 FROM generate_series(1,:tenants*:rows_per_group) i;
ALTER TABLE lab_pack ALTER COLUMN tenant_id SET STATISTICS 350;
CREATE INDEX lab_pack_i ON lab_pack(tenant_id,id) WITH (fillfactor=90);
VACUUM (ANALYZE, PARALLEL 0) lab_pack;
"""
    query=r"""
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'N',c.reltuples,'P',c.relpages,'options',c.reloptions,'K',st.n_distinct,
   'MCV',cardinality(st.most_common_freqs),
   'same_stats',md5(st.most_common_vals::text||st.most_common_freqs::text))))
FROM pg_class c JOIN pg_stats st ON st.tablename='lab_pack'
  AND st.attname='tenant_id' AND st.schemaname=(SELECT nspname FROM pg_namespace
  WHERE oid=pg_my_temp_schema())
WHERE c.oid='pg_temp.lab_pack_i'::regclass;
SELECT tenant_id FROM lab_pack WHERE id=3100000062::bigint \gset
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
 SELECT tenant_id FROM lab_pack WHERE id=3100000062::bigint;
"""
    return head+query+r"""
-- Only the index is rebuilt. Restore its visible option without repacking.
ALTER INDEX pg_temp.lab_pack_i SET (fillfactor=:other);
REINDEX INDEX pg_temp.lab_pack_i;
ALTER INDEX pg_temp.lab_pack_i SET (fillfactor=90);
"""+query
def render(q):
    setup='CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n'
    return setup,script(),[['catalog'],['plan'],['catalog'],['plan']]
def cases():
    assert (Path(__file__).parent/'separator-repro.sql').read_bytes()==script().encode()
    for tag,x in s.t.cases('separator_demo',jobs,render):
        for part in x['parts']:
            a,u,b,v=[doc['Plan']for doc in part['plans']]
            assert a==b and a['K']==a['P']==a['MCV']
            assert a['options']==['fillfactor=90']
            for r in (u,v):
                assert r['Actual Rows']==1 and r['Index Name']=='lab_pack_i'
            def summary(r):return r['Total Cost'],r['Index Searches'],r['Local Hit Blocks']+r['Local Read Blocks']
            print(tag,part['v'],a,summary(u),summary(v))
        yield tag,x
if __name__=='__main__':
    if '--guest'in sys.argv:s.t.guest(jobs,render)
    else:list(cases())
