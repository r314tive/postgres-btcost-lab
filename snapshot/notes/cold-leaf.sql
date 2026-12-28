-- PostgreSQL 20devel 9a96fa1fb5bb, isolated scratch cluster, 8 KiB pages.
-- Run with psql -X -qAt in autocommit. Requires max_prepared_transactions >= 1.
-- This fixture uses a unique prepared transaction. If the run is interrupted,
-- use the GID printed below to roll back that fixture in the same database.
\set ON_ERROR_STOP on
SELECT 1 / ((current_setting('max_prepared_transactions')::int >= 1
   AND current_setting('track_counts')='on')::int) AS prereq \gset
SELECT 'cost_sw_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
\warn Private prepared transaction :lab
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
CREATE EXTENSION pageinspect WITH SCHEMA :"lab";

CREATE TABLE acct (tenant int, code text, ver int, pad text) WITH (autovacuum_enabled = false);
INSERT INTO acct
SELECT 1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(1, 51) AS g(i);
INSERT INTO acct
SELECT -1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(52, 3551) AS g(i);
CREATE UNIQUE INDEX acct_u ON acct (code) INCLUDE (pad);
DELETE FROM acct WHERE tenant = -1;
VACUUM (INDEX_CLEANUP ON, TRUNCATE ON, ANALYZE) acct;
CREATE INDEX acct_ver ON acct (tenant, ver);
BEGIN;
SELECT pg_current_xact_id() AS held_xid \gset
PREPARE TRANSACTION :'lab';
DO $$
DECLARE
    previous_ver int := 7;
BEGIN
    FOR i IN 1..4398 LOOP
        UPDATE acct SET ver = 1000 + i
        WHERE tenant = 1 AND ver = previous_ver;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'missing hot account at iteration %', i;
        END IF;
        previous_ver := 1000 + i;
        COMMIT;
    END LOOP;
END
$$;
VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF, ANALYZE) acct;

SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;

ROLLBACK PREPARED :'lab';
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- plain
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_bitmapscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;


-- bitmap
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
SET LOCAL enable_indexscan = off;
SET LOCAL random_page_cost = 1.1;
SET LOCAL plan_cache_mode = force_generic_plan;
PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
DEALLOCATE bt_probe;
ROLLBACK;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;

SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

DROP TABLE :"lab".acct;
DROP EXTENSION pageinspect;
RESET search_path;
DROP SCHEMA :"lab";
