DO $stream$
DECLARE
    cold int[] := ARRAY[1,2,3,4,5,6,8,10];
    hot int[] := ARRAY[HOT_KEYS];
    weights int[] := ARRAY[0,5,10,25,50,100,100,50,25,10,5,0,10,25,0,100,5,50];
    n constant int := 400;
    commands text[] := ARRAY[]::text[];
    codes text[] := ARRAY[]::text[];
    schedule int[];
    cmd text;
    wanted text;
    got record;
    k int;
    t timestamptz;
    us double precision;
    u oid := 'acct_u'::regclass;
    v oid := 'acct_ver'::regclass;
    u0 bigint;
    v0 bigint;
    g0 bigint;
    g1 bigint;
    cc bigint;
    acc jsonb := '[]'::jsonb;
BEGIN
    SELECT generic_plans,custom_plans INTO STRICT g0,cc
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF cc<>0 OR g0<>2 THEN RAISE EXCEPTION 'stream start'; END IF;
    FOR keynum IN 1..11 LOOP
        wanted:='account-code-with-long-name-'||lpad(keynum::text,40,'0');
        codes[keynum]:=wanted;
        commands[keynum]:=format('EXECUTE bt_probe(%L,%s)',wanted,keynum);
    END LOOP;
    FOR j IN 0..array_length(weights,1) LOOP
        SELECT array_agg(CASE WHEN r<coalesce(weights[j],25)*4
                  THEN hot[1+mod(r,array_length(hot,1))]
                  ELSE cold[1+mod(r,8)] END ORDER BY i)
        INTO schedule
        FROM (SELECT i,mod(169*i+97*j,n) r FROM generate_series(0,n-1) i) params;
        u0:=pg_stat_get_xact_idx_numscans(u);
        v0:=pg_stat_get_xact_idx_numscans(v);
        t:=clock_timestamp();
        FOREACH k IN ARRAY schedule LOOP
            cmd:=commands[k];
            EXECUTE cmd INTO STRICT got;
            IF got.tenant IS DISTINCT FROM 1 OR got.code IS DISTINCT FROM codes[k]
               OR got.ver IS DISTINCT FROM k OR got.pad IS DISTINCT FROM 'x' THEN
               RAISE EXCEPTION 'incorrect stream response for key %',k;
            END IF;
        END LOOP;
        us:=1e6*extract(epoch FROM clock_timestamp()-t)/n;
        IF j>0 THEN
            acc:=acc||jsonb_build_object('pct',weights[j],'us',us,
                  'u',pg_stat_get_xact_idx_numscans(u)-u0,'v',pg_stat_get_xact_idx_numscans(v)-v0);
        END IF;
    END LOOP;
    SELECT generic_plans,custom_plans INTO STRICT g1,cc
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF cc<>0 OR g1-g0<>n*(array_length(weights,1)+1) THEN RAISE EXCEPTION 'stream finish'; END IF;
    PERFORM set_config('lab.stream',jsonb_build_object('hot',hot,'n',n,'before',g0,'after',g1,'batches',acc)::text,true);
END
$stream$;
\echo STEP stream
SELECT current_setting('lab.stream')::json;
