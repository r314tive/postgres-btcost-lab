SET LOCAL application_name = 'plain';
PREPARE bt_plain(text, int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;
\echo STEP plain7
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE bt_plain('account-code-with-long-name-0000000000000000000000000000000000000007',7);
\echo STEP plain8
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE bt_plain('account-code-with-long-name-0000000000000000000000000000000000000008',8);
SET LOCAL application_name = 'btprobe';
DO $compare$
DECLARE
    mode text;
    seq text[] := ARRAY['plain','probe','probe','plain','probe','plain','plain','probe'];
    k int;
    t timestamptz;
    cmd text;
    wanted text;
    got record;
    n int;
    total_us float8;
    calls int;
    u oid := 'acct_u'::regclass;
    v oid := 'acct_ver'::regclass;
    u0 bigint;
    v0 bigint;
    vals jsonb := '[]'::jsonb;
BEGIN
    FOREACH k IN ARRAY ARRAY[7,8] LOOP
        wanted := 'account-code-with-long-name-'||lpad(k::text,40,'0');
        FOR j IN -1..8 LOOP
            n:=CASE WHEN j<1 THEN 32 ELSE 384 END;
            mode:=CASE WHEN j=-1 THEN 'plain' WHEN j=0 THEN 'probe' ELSE seq[j] END;
            cmd:=format('EXECUTE bt_%s(%L,%s)', mode,wanted,k);
            u0:=pg_stat_get_xact_idx_numscans(u);
            v0:=pg_stat_get_xact_idx_numscans(v);
            t:=clock_timestamp();
            FOR i IN 1..n LOOP
                EXECUTE cmd INTO STRICT got;
                IF got.tenant IS DISTINCT FROM 1 OR got.code IS DISTINCT FROM wanted OR
                    got.ver IS DISTINCT FROM k OR got.pad IS DISTINCT FROM 'x' THEN
                    RAISE EXCEPTION 'wrong paired result';
                END IF;
            END LOOP;
            total_us:=1e6*extract(epoch FROM clock_timestamp()-t);
            IF j>=1 THEN
                vals:=vals||jsonb_build_object('key',k,'arm',mode,'us',total_us/n,
                  'u',pg_stat_get_xact_idx_numscans(u)-u0,'v',pg_stat_get_xact_idx_numscans(v)-v0);
            END IF;
        END LOOP;
    END LOOP;
    SELECT count(*) INTO calls FROM pg_prepared_statements
     WHERE name IN ('bt_probe','bt_plain') AND custom_plans=0 AND generic_plans=2+2*(32+4*384);
    IF calls<>2 THEN RAISE EXCEPTION 'generic plan counter mismatch'; END IF;
    PERFORM set_config('lab.cross',jsonb_build_object('n',384,'warm',32,'batches',vals)::text,true);
END
$compare$;
\echo STEP cross
SELECT current_setting('lab.cross')::json;
\echo STEP plaincheck
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE bt_plain('account-code-with-long-name-0000000000000000000000000000000000000007',7);
DEALLOCATE bt_plain;
