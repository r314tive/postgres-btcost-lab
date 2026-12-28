\set ON_ERROR_STOP on
\set QUIET 1
\pset format unaligned
\pset tuples_only on
CREATE TABLE acct (tenant int, code text, ver int, pad text) WITH (autovacuum_enabled = false);
INSERT INTO acct
SELECT 1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(1, 2000) AS g(i);
INSERT INTO acct
SELECT -1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(2001, 5000) AS g(i);
CREATE UNIQUE INDEX acct_u ON acct (code) INCLUDE (pad);
DELETE FROM acct WHERE tenant = -1;
VACUUM (INDEX_CLEANUP ON, TRUNCATE ON, ANALYZE) acct;
CREATE INDEX acct_ver ON acct (tenant, ver);
BEGIN;
SELECT pg_current_xact_id() AS held_xid \gset
PREPARE TRANSACTION 'bt_hold';
DO $$
DECLARE
    previous_ver int := 7;
BEGIN
    FOR i IN 1..2636 LOOP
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
ROLLBACK PREPARED 'bt_hold';
ANALYZE acct;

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
\echo OBS prior
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT * FROM acct WHERE code = 'account-code-with-long-name-0000000000000000000000000000000000000007';
SET LOCAL enable_indexonlyscan = :'seen_saved_ios';
SET LOCAL enable_indexscan = :'seen_saved_idx';
SET LOCAL enable_bitmapscan = :'seen_saved_bitmap';
SET LOCAL enable_seqscan = :'seen_saved_seq';
PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 4636)
\echo CASE hot
\g
DEALLOCATE bt_probe;
ROLLBACK;
