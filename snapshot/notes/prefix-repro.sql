-- Run with psql -X -qAt -f prefix-repro.sql in a fresh scratch database.
-- PostgreSQL 20devel 9a96fa1fb5bb, 8 KiB pages, C locale, default CPU costs.
-- Autocommit is required. Each invocation creates a private schema.
-- Output in order: catalog and counts, normal plan, U only, I only.
\set ON_ERROR_STOP on
SELECT 'wide_sweep_' || pg_backend_pid() || '_' || pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
SET random_page_cost = 4;
SET plan_cache_mode = force_custom_plan;
CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);
ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t (a, b, c);
CREATE INDEX t_x ON t (tenant_id, a);
CREATE TEMP TABLE wide_ids AS
SELECT i, row_number() OVER (ORDER BY left('A' || lpad((i % 19)::text, 2, '0') || repeat(md5((i % 19)::text), 36), 1020), 'B' || (i % 97) || repeat(md5('b' || (i % 97)::text), 21), repeat(md5('c' || i::text), 21), i) AS pos
FROM generate_series(1, 12000) AS g(i);
INSERT INTO t
SELECT i, 1, left('A' || lpad((i % 19)::text, 2, '0') || repeat(md5((i % 19)::text), 36), 1020), 'B' || (i % 97) || repeat(md5('b' || (i % 97)::text), 21), repeat(md5('c' || i::text), 21)
FROM pg_temp.wide_ids WHERE pos <= 3000 ORDER BY pos;
VACUUM ANALYZE t;
INSERT INTO t
SELECT i, 1, left('A' || lpad((i % 19)::text, 2, '0') || repeat(md5((i % 19)::text), 36), 1020), 'B' || (i % 97) || repeat(md5('b' || (i % 97)::text), 21), repeat(md5('c' || i::text), 21)
FROM pg_temp.wide_ids WHERE pos > 3000 ORDER BY pos;
DROP TABLE pg_temp.wide_ids;
SELECT a AS qa FROM t WHERE id = 12000 \gset
SELECT 1 / ((octet_length(:'qa') = 1020)::int) AS width_checked \gset
CREATE INDEX t_by_id ON t (tenant_id, id);

-- The old MCV list covers all five groups seen by ANALYZE. Our key is new.
SELECT n_distinct::int AS d, cardinality(most_common_freqs) AS k,
       (SELECT sum(f::float8) FROM unnest(most_common_freqs) AS u(f)) AS mass,
       :'qa' = ANY(most_common_vals::text::text[]) AS hit,
       round(most_common_freqs[1]::float8 * 3000)::int AS largest
FROM pg_stats WHERE schemaname=:'lab' AND tablename='t'
  AND attname='a' AND NOT inherited \gset old_
SELECT count(*) AS n, count(DISTINCT a) AS d, count(*) FILTER (WHERE a=:'qa') AS m
FROM t \gset now_
SELECT 1 / ((:old_d=5 AND :old_k=5 AND abs(:old_mass-1)<0.000001
             AND NOT :'old_hit'::boolean AND :old_largest=632
             AND :now_n=12000 AND :now_d=19 AND :now_m=632)::int) AS ok \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'old_distinct',:old_d, 'mcv_count',:old_k, 'mcv_mass',:old_mass,
    'key_in_mcv',:'old_hit'::boolean, 'largest_old_group',:old_largest,
    'n',:now_n, 'distinct',:now_d, 'matches',:now_m, 'id',12000,
    'catalog_rows',(SELECT json_object_agg(relname,reltuples)
      FROM pg_class WHERE relnamespace=:'lab'::regnamespace AND relkind IN ('r','i')))));

PREPARE sweep_lookup(text, bigint) AS SELECT id FROM t WHERE a = $1 AND id = $2;
EXECUTE sweep_lookup(:'qa', 12000) \gset got_
SELECT 1 / ((:'got_id'::bigint = 12000)::int) AS id_checked \gset
-- prefix
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE sweep_lookup(:'qa', 12000);
DEALLOCATE sweep_lookup;

BEGIN;
DROP INDEX t_x, t_by_id;
SET LOCAL enable_seqscan = off;
PREPARE sweep_lookup(text, bigint) AS SELECT id FROM t WHERE a = $1 AND id = $2;
EXECUTE sweep_lookup(:'qa', 12000) \gset got_
SELECT 1 / ((:'got_id'::bigint = 12000)::int) AS id_checked \gset
-- prefix_force_t_u
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE sweep_lookup(:'qa', 12000);
DEALLOCATE sweep_lookup;
ROLLBACK;

BEGIN;
DROP INDEX t_u, t_x;
SET LOCAL enable_seqscan = off;
PREPARE sweep_lookup(text, bigint) AS SELECT id FROM t WHERE a = $1 AND id = $2;
EXECUTE sweep_lookup(:'qa', 12000) \gset got_
SELECT 1 / ((:'got_id'::bigint = 12000)::int) AS id_checked \gset
-- prefix_force_t_by_id
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE sweep_lookup(:'qa', 12000);
DEALLOCATE sweep_lookup;
ROLLBACK;
DROP TABLE :"lab".t;
RESET search_path;
DROP SCHEMA :"lab";
RESET random_page_cost;
RESET plan_cache_mode;
