\set ON_ERROR_STOP on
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

-- flip-b8-d3-x1. Create once in this session, then use two independent statements.
CREATE TEMP TABLE lab_flip (id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_flip ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=11462 THEN 1 WHEN i=40351 THEN 2 WHEN i=22925 THEN 3 WHEN i=5656 THEN 4 WHEN i=34545 THEN 5 WHEN i=17276 THEN 6 WHEN i=7 THEN 7 WHEN i=28739 THEN 8 END AS pin FROM generate_series(1,40612) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_flip SELECT 3100000019::bigint+43*i,CASE WHEN i=40612 AND 1=1 THEN 158 ELSE 1+(i-1)%157 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=6 THEN 1 WHEN pos<=23 THEN 2 WHEN pos<=52 THEN 3 WHEN pos<=447 THEN 4 WHEN pos<=937 THEN 5 WHEN pos<=2143 THEN 6 WHEN pos<=5876 THEN 7 WHEN pos<=11686 THEN 8 WHEN pos<=11728 THEN 10000+pos-11686 ELSE 900+(40604-pos)%73 END)::text,7,'0'),162,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+5348),i;
CREATE INDEX lab_flip_a ON lab_flip(a);
CREATE INDEX lab_flip_i ON lab_flip(tenant_id,id);
ALTER TABLE lab_flip ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_flip;

-- low first. The same 32 calls follow the first ten in both runs.
PREPARE probe(text,bigint) AS SELECT id FROM lab_flip WHERE a=$1 AND id=$2;
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','low','executions',10,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','low','executions',42,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
-- One additional diagnostic call with the largest key.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint);
DEALLOCATE probe;

-- high first. The same 32 calls follow the first ten in both runs.
PREPARE probe(text,bigint) AS SELECT id FROM lab_flip WHERE a=$1 AND id=$2;
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
EXECUTE probe(rpad('s0000001',162,'x'), 3100492885::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','high','executions',10,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000005',162,'x'), 3101485454::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000006',162,'x'), 3100742887::bigint) \gset
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint) \gset
EXECUTE probe(rpad('s0000007',162,'x'), 3100000320::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','high','executions',42,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
-- One additional diagnostic call with the largest key.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE probe(rpad('s0000008',162,'x'), 3101235796::bigint);
DEALLOCATE probe;
\elif :b32

-- flip-b32-d5-x1. Create once in this session, then use two independent statements.
CREATE TEMP TABLE lab_flip (id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_flip ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=1 THEN 1 WHEN i=25922 THEN 2 WHEN i=10371 THEN 3 WHEN i=36328 THEN 4 WHEN i=20741 THEN 5 WHEN i=5190 THEN 6 WHEN i=31111 THEN 7 WHEN i=15560 THEN 8 END AS pin FROM generate_series(1,36365) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_flip SELECT 3100000019::bigint+43*i,CASE WHEN i=36365 AND 1=1 THEN 37 ELSE 1+(i-1)%36 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=2 THEN 1 WHEN pos<=6 THEN 2 WHEN pos<=12 THEN 3 WHEN pos<=67 THEN 4 WHEN pos<=139 THEN 5 WHEN pos<=828 THEN 6 WHEN pos<=2737 THEN 7 WHEN pos<=10078 THEN 8 WHEN pos<=10771 THEN 10000+pos-10078 ELSE 900+(36357-pos)%73 END)::text,7,'0'),169,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+5434),i;
CREATE INDEX lab_flip_a ON lab_flip(a);
CREATE INDEX lab_flip_i ON lab_flip(tenant_id,id);
ALTER TABLE lab_flip ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_flip;

-- low first. The same 32 calls follow the first ten in both runs.
PREPARE probe(text,bigint) AS SELECT id FROM lab_flip WHERE a=$1 AND id=$2;
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','low','executions',10,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','low','executions',42,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
-- One additional diagnostic call with the largest key.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint);
DEALLOCATE probe;

-- high first. The same 32 calls follow the first ten in both runs.
PREPARE probe(text,bigint) AS SELECT id FROM lab_flip WHERE a=$1 AND id=$2;
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
EXECUTE probe(rpad('s0000001',169,'x'), 3100000062::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','high','executions',10,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000005',169,'x'), 3100891882::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000007',169,'x'), 3101337792::bigint) \gset
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint) \gset
EXECUTE probe(rpad('s0000006',169,'x'), 3100223189::bigint) \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
'prefix','high','executions',42,'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';
-- One additional diagnostic call with the largest key.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE probe(rpad('s0000008',169,'x'), 3100669099::bigint);
DEALLOCATE probe;
\else
\echo 'Requires 8192 or 32768 bytes per block'
\endif
