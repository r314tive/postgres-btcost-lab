-- PostgreSQL 20devel 9a96fa1fb5bb. psql -X -qAt in a disposable database.
-- C locale. Same table and query values, old ANALYZE, two new groups.
-- Per world: stats, native plan, two-row fallback, id path.
\set ON_ERROR_STOP on
SELECT 'pair_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
SELECT rpad('qqqq',985,'x') AS qa \gset

SET random_page_cost = 4;
SET plan_cache_mode = force_custom_plan;
CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);
ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t (a, b, c);
CREATE INDEX t_x ON t (tenant_id, a);
CREATE INDEX t_a ON t (a);

CREATE INDEX t_by_id ON t (tenant_id, id);
BEGIN ISOLATION LEVEL REPEATABLE READ;
TRUNCATE t;
INSERT INTO t
SELECT i,1+(i-1)%47, rpad('old'||(i%7)::text,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(1,3966) AS keys(i) ORDER BY i;
ANALYZE t;
INSERT INTO t
SELECT CASE WHEN i=15864 THEN 12345 ELSE i END,1+(i-1)%47, rpad(CASE WHEN i=15864 THEN 'qqqq' ELSE 'pppp' END,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(3967,15864) AS keys(i) ORDER BY i;

SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='t' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')),
   'matches',(SELECT count(*)FROM t WHERE a=:'qa'),
   'idrows',(SELECT count(*)FROM t WHERE id=12345))));

-- native
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a = $1 AND id = $2;
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
-- adaptive
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t WHERE a = $1 LIMIT 2),
retry AS MATERIALIZED
  (SELECT count(*) = 2 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
-- id
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1;
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
ROLLBACK;
BEGIN ISOLATION LEVEL REPEATABLE READ;
TRUNCATE t;
INSERT INTO t
SELECT i,1+(i-1)%47, rpad('old'||(i%7)::text,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(1,3966) AS keys(i) ORDER BY i;
ANALYZE t;
INSERT INTO t
SELECT CASE WHEN i=15864 THEN 12345 ELSE i END,1+(i-1)%47, rpad(CASE WHEN i=15864 THEN 'rrrr' ELSE 'qqqq' END,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(3967,15864) AS keys(i) ORDER BY i;

SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='t' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')),
   'matches',(SELECT count(*)FROM t WHERE a=:'qa'),
   'idrows',(SELECT count(*)FROM t WHERE id=12345))));

-- native
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a = $1 AND id = $2;
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
-- adaptive
PREPARE probe(text,bigint) AS WITH first_rows AS MATERIALIZED
  (SELECT id FROM t WHERE a = $1 LIMIT 2),
retry AS MATERIALIZED
  (SELECT count(*) = 2 AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry);
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
-- id
PREPARE probe(text,bigint) AS SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1;
EXECUTE probe(:'qa',12345) \gset hit_
SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);
DEALLOCATE probe;
ROLLBACK;
DROP TABLE :"lab".t;
RESET search_path;
DROP SCHEMA :"lab";
RESET random_page_cost;
RESET plan_cache_mode;
