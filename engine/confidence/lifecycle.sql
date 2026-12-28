DO $lifecycle$
DECLARE
    n constant int := 48;
    cmd text;
    wanted text;
    got record;
    start_at timestamptz;
    keynum int;
    t double precision;
    batches jsonb := '[]'::jsonb;
    step int := 0;
BEGIN
    FOREACH keynum IN ARRAY ARRAY[7,8,7,8,8,7,7,8] LOOP
        step:=step+1;
        wanted:='account-code-with-long-name-'||lpad(keynum::text,40,'0');
        cmd:=format('EXECUTE bt_once(%L,%s)',wanted,keynum);
        start_at:=clock_timestamp();
        FOR i IN 1..n LOOP
            EXECUTE 'PREPARE bt_once(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2';
            EXECUTE cmd INTO STRICT got;
            IF got.ver IS DISTINCT FROM keynum OR got.code IS DISTINCT FROM wanted
               OR got.tenant IS DISTINCT FROM 1 OR got.pad IS DISTINCT FROM 'x' THEN
               RAISE EXCEPTION 'lifecycle mismatch %', keynum;
            END IF;
            EXECUTE 'DEALLOCATE bt_once';
        END LOOP;
        t:=1e6*extract(epoch FROM clock_timestamp()-start_at)/n;
        IF step>2 THEN
            batches:=batches||jsonb_build_object('key',keynum,'us',t);
        END IF;
    END LOOP;
    PERFORM set_config('lab.lifecycle',jsonb_build_object('n',n,'batches',batches)::text,true);
END
$lifecycle$;
\echo STEP life
SELECT current_setting('lab.lifecycle')::json;
