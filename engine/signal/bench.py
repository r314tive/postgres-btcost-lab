"""Benchmarks use fresh cluster pairs. Exclude instrumented NOTICE builds."""
import sys
from pathlib import Path
import fixtures
from fixtures import design,dev

# No extra access to acct between the prior and the actual prepared plan.
# The path under EXPLAIN is recorded. Repeated planning includes SPI, parsing,
# optimization and text EXPLAIN. It is not a timer around btcostestimate.
PLANS = br"""
DO $block$
DECLARE
    t timestamptz;
    txt text;
    first_line text;
    cmd text := 'EXPLAIN (GENERIC_PLAN TRUE, COSTS OFF) SELECT * FROM acct WHERE code=$1 AND ver=$2';
BEGIN
    FOR i IN 1..4200 LOOP
        IF i=201 THEN t := clock_timestamp(); END IF;
        EXECUTE cmd INTO txt;
        IF i=1 THEN first_line := txt; END IF;
        IF txt IS DISTINCT FROM first_line THEN RAISE EXCEPTION 'plan drift'; END IF;
    END LOOP;
    PERFORM set_config('lab.plan_us', (1e6*extract(epoch from clock_timestamp()-t)/4000)::text, true);
    PERFORM set_config('lab.plan_node',first_line,true);
END
$block$;
SELECT 'BENCH ' || json_build_object('planning',current_setting('lab.plan_us')::float,
    'first_line',current_setting('lab.plan_node'),'plans',4000);
"""

# An independent integer key table. Two TIDs per point query on its first
# pass, one after marking. Check actual scan and fetch counts for both.
SCANS = br"""
SET application_name = 'timing';
CREATE TABLE work (id int, v int, payload int) WITH (autovacuum_enabled=false);
INSERT INTO work SELECT i,0,i FROM generate_series(1,16640) g(i);
CREATE UNIQUE INDEX work_u ON work (id) WITH (deduplicate_items=off);
CREATE INDEX work_v ON work (v);
BEGIN;
SELECT pg_current_xact_id() AS warm_xid \gset
PREPARE TRANSACTION 'bt_timing';
UPDATE work SET v=1;
ROLLBACK PREPARED 'bt_timing';
ANALYZE work;
SET enable_seqscan = off;
SET enable_indexonlyscan = off;
SET enable_bitmapscan = off;
SET plan_cache_mode = force_generic_plan;
SELECT pg_stat_force_next_flush();
BEGIN;
DO $block$
DECLARE
    a bigint;
    b bigint;
    c bigint;
    n int := 16384;
    t timestamptz;
    us double precision;
    val int;
    data jsonb := '[]'::jsonb;
BEGIN
    FOR pass IN 1..3 LOOP
        FOR i IN 1..16640 LOOP
            IF i=257 THEN
                a:=pg_stat_get_xact_idx_numscans('work_u'::regclass);
                b:=pg_stat_get_xact_idx_tuples_returned('work_u'::regclass);
                c:=pg_stat_get_xact_idx_tuples_fetched('work_u'::regclass);
                t:=clock_timestamp();
            END IF;
            SELECT payload INTO STRICT val FROM work WHERE id=i;
            IF val<>i THEN RAISE EXCEPTION 'wrong key'; END IF;
        END LOOP;
        us:=1e6*extract(epoch from clock_timestamp()-t)/n;
        a:=pg_stat_get_xact_idx_numscans('work_u'::regclass)-a;
        b:=pg_stat_get_xact_idx_tuples_returned('work_u'::regclass)-b;
        c:=pg_stat_get_xact_idx_tuples_fetched('work_u'::regclass)-c;
        IF a<>n OR c<>n OR b<>n*(CASE WHEN pass=1 THEN 2 ELSE 1 END) THEN
            RAISE EXCEPTION 'unexpected access % % %',a,b,c;
        END IF;
        data:=data||jsonb_build_object('pass',pass,'mean_us',us,'scans',a,'returned',b,'fetched',c);
    END LOOP;
    PERFORM set_config('lab.passes',data::text,true);
END
$block$;
SELECT 'BENCH ' || json_build_object('passes',current_setting('lab.passes')::json);
COMMIT;
"""


def cells():
    key="t002844-pinned-before.sql"
    sql=dev()[key]
    anchor=b"PREPARE bt_probe("
    return {key:sql.replace(anchor,PLANS+anchor,1)+SCANS}


if __name__=="__main__":
    design.save(cells(),Path(sys.argv[1])/"timing")
