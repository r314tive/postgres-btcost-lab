\set ON_ERROR_STOP on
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

-- 32756 rows. Only the tenant of the last generated id differs.
CREATE TEMP TABLE lab_onecell_127(id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_onecell_127 ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=9272 THEN 1 WHEN i=23116 THEN 2 WHEN i=3 THEN 3 WHEN i=13847 THEN 4 WHEN i=27818 THEN 5 WHEN i=4578 THEN 6 WHEN i=18549 THEN 7 WHEN i=32520 THEN 8 END AS pin FROM generate_series(1,32756) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_onecell_127 SELECT 3100000019::bigint+43*i,CASE WHEN i=32756 AND 0=1 THEN 128 ELSE 1+(i-1)%127 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=27 THEN 1 WHEN pos<=83 THEN 2 WHEN pos<=201 THEN 3 WHEN pos<=375 THEN 4 WHEN pos<=596 THEN 5 WHEN pos<=899 THEN 6 WHEN pos<=1311 THEN 7 WHEN pos<=2035 THEN 8 ELSE 900 END)::text,7,'0'),126,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+3126),i;
CREATE INDEX lab_onecell_127_a ON lab_onecell_127(a);
CREATE INDEX lab_onecell_127_i ON lab_onecell_127(tenant_id,id);
ALTER TABLE lab_onecell_127 ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_onecell_127;
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'rows',count(*),'K',count(DISTINCT tenant_id),
    'P',(SELECT relpages FROM pg_class WHERE oid='pg_temp.lab_onecell_127_i'::regclass)))) FROM lab_onecell_127;

-- Unconstrained choice. Same answer in both tables.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT id FROM lab_onecell_127 WHERE a=rpad('s0000004',126,'x') AND id=3100595440::bigint;
-- Observe the competing index separately, without the residual filter.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT a FROM lab_onecell_127 WHERE id=3100595440::bigint;

-- 32756 rows. Only the tenant of the last generated id differs.
CREATE TEMP TABLE lab_onecell_128(id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_onecell_128 ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=9272 THEN 1 WHEN i=23116 THEN 2 WHEN i=3 THEN 3 WHEN i=13847 THEN 4 WHEN i=27818 THEN 5 WHEN i=4578 THEN 6 WHEN i=18549 THEN 7 WHEN i=32520 THEN 8 END AS pin FROM generate_series(1,32756) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_onecell_128 SELECT 3100000019::bigint+43*i,CASE WHEN i=32756 AND 1=1 THEN 128 ELSE 1+(i-1)%127 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=27 THEN 1 WHEN pos<=83 THEN 2 WHEN pos<=201 THEN 3 WHEN pos<=375 THEN 4 WHEN pos<=596 THEN 5 WHEN pos<=899 THEN 6 WHEN pos<=1311 THEN 7 WHEN pos<=2035 THEN 8 ELSE 900 END)::text,7,'0'),126,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+3126),i;
CREATE INDEX lab_onecell_128_a ON lab_onecell_128(a);
CREATE INDEX lab_onecell_128_i ON lab_onecell_128(tenant_id,id);
ALTER TABLE lab_onecell_128 ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_onecell_128;
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'rows',count(*),'K',count(DISTINCT tenant_id),
    'P',(SELECT relpages FROM pg_class WHERE oid='pg_temp.lab_onecell_128_i'::regclass)))) FROM lab_onecell_128;

-- Unconstrained choice. Same answer in both tables.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT id FROM lab_onecell_128 WHERE a=rpad('s0000004',126,'x') AND id=3100595440::bigint;
-- Observe the competing index separately, without the residual filter.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT a FROM lab_onecell_128 WHERE id=3100595440::bigint;
\elif :b32

-- 50098 rows. Only the tenant of the last generated id differs.
CREATE TEMP TABLE lab_onecell_49(id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_onecell_49 ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=42876 THEN 1 WHEN i=21415 THEN 2 WHEN i=3 THEN 3 WHEN i=35725 THEN 4 WHEN i=14264 THEN 5 WHEN i=50035 THEN 6 WHEN i=28574 THEN 7 WHEN i=7113 THEN 8 END AS pin FROM generate_series(1,50098) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_onecell_49 SELECT 3100000019::bigint+43*i,CASE WHEN i=50098 AND 0=1 THEN 50 ELSE 1+(i-1)%49 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=40 THEN 1 WHEN pos<=127 THEN 2 WHEN pos<=249 THEN 3 WHEN pos<=417 THEN 4 WHEN pos<=632 THEN 5 WHEN pos<=923 THEN 6 WHEN pos<=1294 THEN 7 WHEN pos<=1935 THEN 8 ELSE 900 END)::text,7,'0'),260,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+2701),i;
CREATE INDEX lab_onecell_49_a ON lab_onecell_49(a);
CREATE INDEX lab_onecell_49_i ON lab_onecell_49(tenant_id,id);
ALTER TABLE lab_onecell_49 ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_onecell_49;
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'rows',count(*),'K',count(DISTINCT tenant_id),
    'P',(SELECT relpages FROM pg_class WHERE oid='pg_temp.lab_onecell_49_i'::regclass)))) FROM lab_onecell_49;

-- Unconstrained choice. Same answer in both tables.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT id FROM lab_onecell_49 WHERE a=rpad('s0000003',260,'x') AND id=3100000148::bigint;
-- Observe the competing index separately, without the residual filter.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT a FROM lab_onecell_49 WHERE id=3100000148::bigint;

-- 50098 rows. Only the tenant of the last generated id differs.
CREATE TEMP TABLE lab_onecell_50(id bigint NOT NULL, tenant_id int NOT NULL,
    a text COLLATE "C", pad text) WITH (parallel_workers=0);
ALTER TABLE lab_onecell_50 ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH gen AS (SELECT i, CASE WHEN i=42876 THEN 1 WHEN i=21415 THEN 2 WHEN i=3 THEN 3 WHEN i=35725 THEN 4 WHEN i=14264 THEN 5 WHEN i=50035 THEN 6 WHEN i=28574 THEN 7 WHEN i=7113 THEN 8 END AS pin FROM generate_series(1,50098) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO lab_onecell_50 SELECT 3100000019::bigint+43*i,CASE WHEN i=50098 AND 1=1 THEN 50 ELSE 1+(i-1)%49 END,
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin WHEN pos<=40 THEN 1 WHEN pos<=127 THEN 2 WHEN pos<=249 THEN 3 WHEN pos<=417 THEN 4 WHEN pos<=632 THEN 5 WHEN pos<=923 THEN 6 WHEN pos<=1294 THEN 7 WHEN pos<=1935 THEN 8 ELSE 900 END)::text,7,'0'),260,'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+2701),i;
CREATE INDEX lab_onecell_50_a ON lab_onecell_50(a);
CREATE INDEX lab_onecell_50_i ON lab_onecell_50(tenant_id,id);
ALTER TABLE lab_onecell_50 ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) lab_onecell_50;
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'rows',count(*),'K',count(DISTINCT tenant_id),
    'P',(SELECT relpages FROM pg_class WHERE oid='pg_temp.lab_onecell_50_i'::regclass)))) FROM lab_onecell_50;

-- Unconstrained choice. Same answer in both tables.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT id FROM lab_onecell_50 WHERE a=rpad('s0000003',260,'x') AND id=3100000148::bigint;
-- Observe the competing index separately, without the residual filter.
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT a FROM lab_onecell_50 WHERE id=3100000148::bigint;
\else
\echo 'Requires 8192 or 32768 bytes per block'
\endif
