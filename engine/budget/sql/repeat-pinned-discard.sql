\set ON_ERROR_STOP on
\set QUIET 1
\pset format unaligned
\pset tuples_only on
CREATE EXTENSION dblink;
SELECT dblink_connect('writer', format('host=%s port=%s dbname=%s user=%s',
  current_setting('data_directory'),current_setting('port'),current_database(),current_user));
SELECT 1 / ((pid <> pg_backend_pid())::int) AS separate FROM
  dblink('writer','SELECT pg_backend_pid()') AS d(pid int) \gset
CREATE TABLE acct (tenant int, code text, ver int, pad text) WITH (autovacuum_enabled = false);
INSERT INTO acct
SELECT 1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(1, 2000) AS g(i);
CREATE UNIQUE INDEX acct_u ON acct (code);
CREATE INDEX acct_ver ON acct (tenant, ver);
BEGIN;
SELECT pg_current_xact_id() AS held_xid \gset
PREPARE TRANSACTION 'bt_hold';
DO $$
DECLARE
    previous_ver int := 9;
BEGIN
    FOR i IN 1..1199 LOOP
        UPDATE acct SET ver = 2000 + i
        WHERE tenant = 1 AND ver = previous_ver;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'missing hot account at iteration %', i;
        END IF;
        previous_ver := 2000 + i;
        COMMIT;
    END LOOP;
END
$$;
ANALYZE acct;
SET application_name = 'btprobe';

SELECT pg_stat_force_next_flush();
\echo LAB catalog
SELECT json_build_object(
 'block', current_setting('block_size')::int,
 'version', current_setting('server_version'),
 'pin', (SELECT count(*) FROM pg_prepared_xacts),
 'physical', (SELECT json_agg(row_to_json(c)) FROM
  (SELECT relname,relpages,reltuples,relallvisible,pg_relation_size(oid) AS bytes
   FROM pg_class WHERE relnamespace='public'::regnamespace
    AND relkind IN ('r','i') ORDER BY 1) c),
 'counts', (SELECT row_to_json(s) FROM
  (SELECT n_live_tup,n_dead_tup,n_tup_upd,n_tup_hot_upd,n_tup_ins,n_tup_del
   FROM pg_stat_all_tables WHERE relid='acct'::regclass) s));
SET random_page_cost = 4;
SET plan_cache_mode = force_generic_plan;
ROLLBACK PREPARED 'bt_hold';
SELECT 1 / ((count(*) = 0)::int) AS pin_ok FROM pg_prepared_xacts \gset
BEGIN;
SELECT current_setting('enable_seqscan') AS seq,
       current_setting('enable_bitmapscan') AS bitmap,
       current_setting('enable_indexscan') AS idx,
       current_setting('enable_indexonlyscan') AS ios
\gset seen_saved_
SET LOCAL enable_seqscan = off;
SET LOCAL enable_bitmapscan = off;
SET LOCAL enable_indexscan = on;
SET LOCAL enable_indexonlyscan = off;
\echo STEP priorstate
SELECT json_build_object(
 'xmin',pg_snapshot_xmin(pg_current_snapshot())::text,
 'xmax',pg_snapshot_xmax(pg_current_snapshot())::text,
 'pages',pg_relation_size('acct')/8192,
 'prior_pages',(SELECT relpages FROM pg_class WHERE oid='acct'::regclass),
 'oid','acct_u'::regclass::oid,
 'writer',EXISTS (SELECT FROM pg_locks WHERE relation='acct'::regclass
    AND pid<>pg_backend_pid() AND mode='RowExclusiveLock' AND granted),
 'dead',pg_stat_get_dead_tuples('acct'::regclass),
 'updates',pg_stat_get_tuples_updated('acct'::regclass));
\echo OBS prior
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT * FROM acct WHERE code = 'account-code-with-long-name-0000000000000000000000000000000000000009';
SET LOCAL enable_indexonlyscan = :'seen_saved_ios';
SET LOCAL enable_indexscan = :'seen_saved_idx';
SET LOCAL enable_bitmapscan = :'seen_saved_bitmap';
SET LOCAL enable_seqscan = :'seen_saved_seq';
COMMIT;
SELECT 1 / ((count(*) = 0)::int) AS pin_ok FROM pg_prepared_xacts \gset
BEGIN;
PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;
\echo STEP warm
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE  bt_probe('account-code-with-long-name-0000000000000000000000000000000000000009', 3199);
SELECT dblink_exec('writer','BEGIN');
SELECT dblink_exec('writer',$w$DO $$
BEGIN
  FOR i IN 1..1199 LOOP
    UPDATE acct SET ver=5000+i WHERE ver=CASE WHEN i=1 THEN 7 ELSE 4999+i END;
    IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
  END LOOP;
END$$;$w$);
DISCARD PLANS;
\echo STEP readstate
SELECT json_build_object(
 'xmin',pg_snapshot_xmin(pg_current_snapshot())::text,
 'xmax',pg_snapshot_xmax(pg_current_snapshot())::text,
 'pages',pg_relation_size('acct')/8192,
 'prior_pages',(SELECT relpages FROM pg_class WHERE oid='acct'::regclass),
 'oid','acct_u'::regclass::oid,
 'writer',EXISTS (SELECT FROM pg_locks WHERE relation='acct'::regclass
    AND pid<>pg_backend_pid() AND mode='RowExclusiveLock' AND granted),
 'dead',pg_stat_get_dead_tuples('acct'::regclass),
 'updates',pg_stat_get_tuples_updated('acct'::regclass));
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7)
\echo CASE hot
\g
\echo STEP again0
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE  bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7);
\echo STEP again1
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE  bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7);
\echo STEP again2
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE  bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000008', 8)
\echo CASE cold
\g
DEALLOCATE bt_probe;
ROLLBACK;
SELECT dblink_exec('writer','ROLLBACK');
SELECT dblink_disconnect('writer');
BEGIN;
DROP INDEX acct_ver;
SET LOCAL enable_seqscan = off;
PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7)
\echo CASE hot_force_u
\g
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000008', 8)
\echo CASE cold_force_u
\g
DEALLOCATE bt_probe;
ROLLBACK;
BEGIN;
DROP INDEX acct_u;
SET LOCAL enable_seqscan = off;
PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 7)
\echo CASE hot_force_ver
\g
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000008', 8)
\echo CASE cold_force_ver
\g
DEALLOCATE bt_probe;
ROLLBACK;

\echo LAB result
SELECT json_build_object('pins', (SELECT count(*) FROM pg_prepared_xacts),
 'keys', (SELECT json_agg(json_build_array(tenant,right(code,1),ver,pad) ORDER BY code)
 FROM acct WHERE code IN ('account-code-with-long-name-'||lpad('7',40,'0'),
                          'account-code-with-long-name-'||lpad('8',40,'0'))));
