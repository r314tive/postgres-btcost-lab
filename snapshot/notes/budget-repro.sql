-- PostgreSQL 20devel 9a96fa1fb5bb, 8 KiB, C locale. Run with psql -X -qAt.
-- Use a disposable database. Each line pair below contains EXPLAIN JSON
-- and the cumulative number of custom/generic plans of the statement.
-- Calls 1 and 11 ask for the same absent key. Calls 3 and 7 return two ids.
\set ON_ERROR_STOP on
SELECT 'budget_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;

SET random_page_cost = 4;
SET plan_cache_mode = force_custom_plan;
CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);
ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t (a, b, c);
CREATE INDEX t_x ON t (tenant_id, a);
CREATE INDEX t_a ON t (a);
CREATE INDEX t_by_id ON t (tenant_id, id);
INSERT INTO t
SELECT i,1+(i-1)%63, rpad('old'||(i%9)::text,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(1,4863) AS keys(i) ORDER BY i;
ANALYZE t;
WITH labels(grp,m,hits) AS (VALUES
    ('absent', 0, ARRAY[]::int[]),
    ('single', 1, ARRAY[1]::int[]),
    ('pair', 2, ARRAY[1,2]::int[]),
    ('edge', 15, ARRAY[]::int[]),
    ('mid', 971, ARRAY[486]::int[]),
    ('bulk', 13601, ARRAY[1,13601]::int[])
), expanded AS (
    SELECT grp,m,hits,j FROM labels CROSS JOIN LATERAL generate_series(1,m) AS g(j)
), numbered AS (
    SELECT grp,hits,j,4863+row_number() OVER (ORDER BY grp,j)::int AS i FROM expanded
)
INSERT INTO t
SELECT CASE WHEN j=ANY(hits) THEN 12345 WHEN i=12345 THEN 19454 ELSE i END,
       1+(i-1)%63, rpad(grp,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM numbered ORDER BY numbered.i;

SELECT 1 / ((count(*)=19453 AND count(DISTINCT id)=19448
    AND count(DISTINCT tenant_id)=63 AND count(*) FILTER (WHERE id=12345)=6
    AND bool_and(octet_length(a)=985))::int) AS population_ok FROM t \gset
SELECT 1 / ((n_distinct=9 AND cardinality(most_common_freqs)=9)::int) AS prior_ok
FROM pg_stats WHERE schemaname=current_schema() AND tablename='t' AND attname='a' AND NOT inherited \gset
WITH expected(grp,m,hits) AS (VALUES
    ('absent', 0, ARRAY[]::int[]),
    ('single', 1, ARRAY[1]::int[]),
    ('pair', 2, ARRAY[1,2]::int[]),
    ('edge', 15, ARRAY[]::int[]),
    ('mid', 971, ARRAY[486]::int[]),
    ('bulk', 13601, ARRAY[1,13601]::int[])
), ranked AS (
    SELECT rtrim(a,'x') AS grp, id, row_number() OVER
      (PARTITION BY rtrim(a,'x') ORDER BY ctid)::int AS j
    FROM t WHERE left(a,3)<>'old'
), observed AS (
    SELECT grp,count(*) AS observed_m,
           array_agg(j ORDER BY j) FILTER (WHERE id=12345) AS observed_hits
    FROM ranked GROUP BY grp
)
SELECT 1 / (bool_and(m=coalesce(observed_m,0)
    AND hits=coalesce(observed_hits,ARRAY[]::int[]))::int) AS ranks_ok
FROM expected LEFT JOIN observed USING(grp) \gset

SET plan_cache_mode = auto;

-- adaptive
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t WHERE a = $1 LIMIT 2),
retry AS MATERIALIZED
  (SELECT count(*) = 2 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
-- 1. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 2. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 3. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 4. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 5. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 6. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 7. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 8. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 9. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 10. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 11. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 12. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
DEALLOCATE probe;

-- q2
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t
   WHERE a >= $1 AND a <= $1
   ORDER BY a
   LIMIT 2),
retry AS MATERIALIZED
  (SELECT count(*) = 2 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
-- 1. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 2. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 3. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 4. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 5. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 6. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 7. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 8. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 9. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 10. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 11. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 12. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
DEALLOCATE probe;

-- q8
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t
   WHERE a >= $1 AND a <= $1
   ORDER BY a
   LIMIT 8),
retry AS MATERIALIZED
  (SELECT count(*) = 8 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
-- 1. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 2. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 3. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 4. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 5. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 6. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 7. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 8. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 9. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 10. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 11. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 12. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
DEALLOCATE probe;

-- q32
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t
   WHERE a >= $1 AND a <= $1
   ORDER BY a
   LIMIT 32),
retry AS MATERIALIZED
  (SELECT count(*) = 32 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
-- 1. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 2. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 3. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 4. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 5. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 6. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 7. pair  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('pair',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 8. edge  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('edge',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 9. mid  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('mid',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 10. bulk  (2 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('bulk',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 11. absent  (0 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('absent',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
-- 12. single  (1 rows)
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('single',985,'x'),12345);
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';
DEALLOCATE probe;
DROP TABLE :"lab".t;
RESET search_path;
DROP SCHEMA :"lab";
RESET random_page_cost;
RESET plan_cache_mode;
