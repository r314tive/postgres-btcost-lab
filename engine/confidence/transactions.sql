COMMIT;
DO $mix$
DECLARE
    repeats constant int := 192;
    keynum int;
    span int;
    wanted text;
    cmd text;
    got record;
    t timestamptz;
    us double precision;
    rounds int := 0;
    g0 bigint;
    g1 bigint;
    custom_n bigint;
    acc jsonb := '[]'::jsonb;
BEGIN
    SELECT generic_plans,custom_plans INTO STRICT g0,custom_n
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF custom_n<>0 THEN RAISE EXCEPTION 'before mix'; END IF;
    FOREACH span IN ARRAY ARRAY[1,16,4,4,16,1,16,1,4] LOOP
        rounds:=rounds+1;
        FOREACH keynum IN ARRAY ARRAY[7,8] LOOP
            wanted:='account-code-with-long-name-'||lpad(keynum::text,40,'0');
            cmd:=format('EXECUTE bt_probe(%L,%s)',wanted,keynum);
            COMMIT;
            t:=clock_timestamp();
            FOR i IN 1..repeats LOOP
                EXECUTE cmd INTO STRICT got;
                IF got.tenant IS DISTINCT FROM 1 OR got.code IS DISTINCT FROM wanted OR
                    got.ver IS DISTINCT FROM keynum OR got.pad IS DISTINCT FROM 'x' THEN
                    RAISE EXCEPTION 'incorrect value';
                END IF;
                IF i % span=0 THEN COMMIT; END IF;
            END LOOP;
            us:=1e6*extract(epoch FROM clock_timestamp()-t)/repeats;
            acc:=acc||jsonb_build_object('key',keynum,'span',span,'us',us);
        END LOOP;
    END LOOP;
    SELECT generic_plans,custom_plans INTO STRICT g1,custom_n
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF custom_n<>0 OR g1-g0<>rounds*2*repeats THEN RAISE EXCEPTION 'after mix'; END IF;
    PERFORM set_config('lab.txmix',jsonb_build_object('n',repeats,'before',g0,'after',g1,'batches',acc)::text,false);
END
$mix$;
\echo STEP txmix
SELECT current_setting('lab.txmix')::json;
BEGIN;
