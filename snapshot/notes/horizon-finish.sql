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

SET random_page_cost=1.1;
SET plan_cache_mode=force_generic_plan;
SET enable_seqscan=off;
SET enable_indexonlyscan=off;
SET enable_indexscan=off;
SET enable_bitmapscan=on;
PREPARE m(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SET enable_indexscan=on;
SET enable_bitmapscan=off;
PREPARE i(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (FORMAT JSON) EXECUTE i('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
RESET enable_indexscan; RESET enable_indexonlyscan; RESET enable_bitmapscan; RESET enable_seqscan;
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

ROLLBACK PREPARED :'lab';
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE i('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE i('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE m('account-code-with-long-name-0000000000000000000000000000000000000007',5398);
SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;

DEALLOCATE i; DEALLOCATE m;
DROP TABLE :"lab".acct;
RESET search_path;
DROP SCHEMA :"lab";
