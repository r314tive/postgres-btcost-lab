-- PostgreSQL 20devel 9a96fa1fb5bb. C locale, 8 KiB. Only use a fresh scratch database.
-- psql -X -qAt -f thisfile.sql. Seven bindings, in both orders, then forward again.
\set ON_ERROR_STOP on
SELECT 'cost_refresh_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path=:"lab",pg_catalog;
SET random_page_cost = 4;
SET plan_cache_mode = force_custom_plan;
CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);
ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t (a, b, c);
CREATE INDEX t_x ON t (tenant_id, a);
CREATE INDEX t_a ON t (a);
CREATE INDEX t_by_id ON t (tenant_id, id);
INSERT INTO t
SELECT i,1+(i-1)%121, rpad('old'||(i%13)::text,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(1,4447) AS keys(i) ORDER BY i;
ANALYZE t;
WITH labels(grp,m,hits) AS (VALUES
    ('absent', 0, ARRAY[]::int[]),
    ('single', 1, ARRAY[1]::int[]),
    ('pair', 2, ARRAY[]::int[]),
    ('edge', 43, ARRAY[1,43]::int[]),
    ('mid', 829, ARRAY[415]::int[]),
    ('bulk', 12467, ARRAY[1,12467]::int[])
), expanded AS (
    SELECT grp,m,hits,j FROM labels CROSS JOIN LATERAL generate_series(1,m) AS g(j)
), numbered AS (
    SELECT grp,hits,j,4447+row_number() OVER (ORDER BY grp,j)::int AS i FROM expanded
)
INSERT INTO t
SELECT CASE WHEN j=ANY(hits) THEN 12345 WHEN i=12345 THEN 17790 ELSE i END,
       1+(i-1)%121, rpad(grp,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM numbered ORDER BY numbered.i;

SELECT 1 / ((count(*)=17789 AND count(DISTINCT id)=17784
    AND count(DISTINCT tenant_id)=121 AND count(*) FILTER (WHERE id=12345)=6
    AND bool_and(octet_length(a)=985))::int) AS population_ok FROM t \gset
SELECT 1 / ((n_distinct=13 AND cardinality(most_common_freqs)=13)::int) AS prior_ok
FROM pg_stats WHERE schemaname=current_schema() AND tablename='t' AND attname='a' AND NOT inherited \gset
WITH expected(grp,m,hits) AS (VALUES
    ('absent', 0, ARRAY[]::int[]),
    ('single', 1, ARRAY[1]::int[]),
    ('pair', 2, ARRAY[]::int[]),
    ('edge', 43, ARRAY[1,43]::int[]),
    ('mid', 829, ARRAY[415]::int[]),
    ('bulk', 12467, ARRAY[1,12467]::int[])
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

SET plan_cache_mode=auto;
SELECT rpad('absent',985,'x') AS v_absent \gset
SELECT rpad('single',985,'x') AS v_single \gset
SELECT rpad('pair',985,'x') AS v_pair \gset
SELECT rpad('edge',985,'x') AS v_edge \gset
SELECT rpad('mid',985,'x') AS v_mid \gset
SELECT rpad('bulk',985,'x') AS v_bulk \gset
SELECT rpad('old1',985,'x') AS v_known \gset
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;
-- absent stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- single stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- pair stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- edge stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- mid stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- bulk stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- known stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
-- known stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
-- bulk stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- mid stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- edge stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- pair stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- single stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- absent stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- absent stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- single stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- pair stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- edge stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- mid stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- bulk stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- known stale
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
DEALLOCATE probe;
ANALYZE t;
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;
-- absent refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- single refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- pair refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- edge refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- mid refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- bulk refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- known refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
-- known refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
-- bulk refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- mid refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- edge refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- pair refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- single refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- absent refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- absent refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_absent',12345);
-- single refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_single',12345);
-- pair refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_pair',12345);
-- edge refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_edge',12345);
-- mid refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_mid',12345);
-- bulk refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_bulk',12345);
-- known refreshed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_known',1);
DEALLOCATE probe;
DROP TABLE :"lab".t;
RESET search_path;
DROP SCHEMA :"lab";
