\set ON_ERROR_STOP on
\set QUIET 1
\pset format unaligned
\pset tuples_only on
CREATE TABLE acct (tenant int, code text, ver int, pad text) WITH (autovacuum_enabled = false);
INSERT INTO acct
SELECT 1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(1, 149) AS g(i);
INSERT INTO acct (tenant, ver) SELECT 0, i FROM generate_series(1, 1800) AS g(i);
INSERT INTO acct
SELECT 1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(150, 150) AS g(i);
INSERT INTO acct
SELECT -1, 'account-code-with-long-name-' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series(151, 3650) AS g(i);
DELETE FROM acct WHERE tenant = 0;
VACUUM (TRUNCATE OFF, ANALYZE) acct;
CREATE UNIQUE INDEX acct_u ON acct (code);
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
    FOR i IN 1..1199 LOOP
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
PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007', 2199)
\echo CASE hot
\g
DEALLOCATE bt_probe;
ROLLBACK;
