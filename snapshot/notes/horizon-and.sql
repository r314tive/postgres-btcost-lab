-- PostgreSQL 20devel 9a96fa1fb5bb, isolated scratch cluster, 8 KiB pages.
-- Run with psql -X -qAt in autocommit. Requires max_prepared_transactions >= 2.
-- This fixture uses two unique prepared transactions. If the run is interrupted,
-- check both fixture GIDs below and roll back outstanding ones in the same database.
\set ON_ERROR_STOP on
SELECT 1 / ((current_setting('max_prepared_transactions')::int >= 2
   AND current_setting('track_counts')='on')::int) AS prereq \gset
SELECT 'cost_xy_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
\warn Private prepared transaction :lab
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
SELECT :'lab'||'_later' AS later \gset
\warn Second private prepared transaction :later
CREATE EXTENSION pageinspect WITH SCHEMA :"lab";
CREATE TABLE acct(tenant int, ver int, code text, pad text) WITH (autovacuum_enabled=false);
INSERT INTO acct VALUES (1,-200,'alpha',repeat('x',26)),(1,-200,'bravo',repeat('x',26));
CREATE UNIQUE INDEX acct_u ON acct(code) INCLUDE (tenant) WHERE code IS NOT NULL;
CREATE INDEX acct_ver ON acct(tenant,ver);
BEGIN;
SELECT pg_current_xact_id() AS xid1 \gset
PREPARE TRANSACTION :'lab';

DO $$
BEGIN
    FOR i IN 1..64 LOOP
        UPDATE acct SET ver=-i WHERE code='alpha';
        IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
        INSERT INTO acct(tenant,ver,code,pad)
        SELECT 1,CASE WHEN i % 8 = 0 AND g=1 THEN 1 ELSE 1000+i*150+g END,
               NULL,repeat('x',32) FROM generate_series(1,106) g;
        COMMIT;
    END LOOP;
END
$$;
DO $$
BEGIN
    FOR i IN 1..64 LOOP
        UPDATE acct SET ver=-i WHERE code='bravo';
        IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
        COMMIT;
    END LOOP;
END
$$;
BEGIN;
SELECT pg_current_xact_id() AS xid2 \gset
PREPARE TRANSACTION :'later';

DO $$
BEGIN
    FOR i IN 1..64 LOOP
        UPDATE acct SET ver=CASE WHEN i=64 THEN 1 ELSE -64-i END WHERE code='alpha';
        IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
        COMMIT;
    END LOOP;
END
$$;
DO $$
BEGIN
    FOR i IN 1..64 LOOP
        UPDATE acct SET ver=CASE WHEN i=64 THEN 1 ELSE -64-i END WHERE code='bravo';
        IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
        INSERT INTO acct(tenant,ver,code,pad)
        SELECT 1,CASE WHEN i % 8 = 0 AND g=1 THEN 1 ELSE 100000+i*150+g END,
               NULL,repeat('x',32) FROM generate_series(1,106) g;
        COMMIT;
    END LOOP;
END
$$;
VACUUM (INDEX_CLEANUP ON, ANALYZE) acct;
SET random_page_cost=1.1;
SET plan_cache_mode=force_generic_plan;
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;

BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_bitmapscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;

BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE ver=$2 OFFSET 0) v WHERE code=$1;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
ROLLBACK PREPARED :'lab';
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;

BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_bitmapscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')))));

WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;

BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL enable_indexscan=off;
PREPARE z(text,int) AS SELECT * FROM (SELECT * FROM acct WHERE ver=$2 OFFSET 0) v WHERE code=$1;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;

BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL cpu_tuple_cost=1;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL cpu_tuple_cost=1;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL cpu_tuple_cost=1;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code BETWEEN $1 AND $1 AND ver=$2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
BEGIN;
SET LOCAL enable_seqscan=off;
SET LOCAL enable_indexscan=off;
SET LOCAL enable_indexonlyscan=off;
SET LOCAL cpu_tuple_cost=1;
PREPARE z(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver BETWEEN $2 AND $2;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('alpha',1);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE z('bravo',1);
DEALLOCATE z;
ROLLBACK;
WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;

ROLLBACK PREPARED :'later';
DROP TABLE :"lab".acct;
DROP EXTENSION pageinspect;
RESET search_path;
DROP SCHEMA :"lab";
