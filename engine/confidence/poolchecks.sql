-- Only on the disposable Workbench cluster. Cause ordinary errors during an
-- index scan and verify subsequent calls, cursor shutdown and empty storage.
SET LOCAL enable_seqscan = off;
SET LOCAL enable_bitmapscan = off;
SET LOCAL enable_indexonlyscan = off;
\echo STEP pool_before
SELECT json_build_array(count(*),coalesce(sum(total_bytes),0),coalesce(sum(total_nblocks),0))
FROM pg_backend_memory_contexts WHERE name='Lab Btree Batch';
DO $control$
DECLARE r record; i int; code7 text := 'account-code-with-long-name-' || lpad('7',40,'0');
        v integer; err integer := 0;
BEGIN
    FOR i IN 1..96 LOOP
        BEGIN
            SELECT 1/(ver-7) INTO STRICT v FROM acct WHERE code=code7;
        EXCEPTION WHEN division_by_zero THEN
            err:=err+1;
        END;
        EXECUTE format('EXECUTE bt_probe(%L,7)',code7) INTO STRICT r;
        IF r.tenant IS DISTINCT FROM 1 OR r.code IS DISTINCT FROM code7 OR
           r.ver IS DISTINCT FROM 7 OR r.pad IS DISTINCT FROM 'x' THEN
            RAISE EXCEPTION 'wrong result after error';
        END IF;
    END LOOP;
    IF err<>96 THEN RAISE EXCEPTION 'unexpected error count'; END IF;
END
$control$;
\echo STEP pool_errors
SELECT json_build_array(count(*),coalesce(sum(total_bytes),0),coalesce(sum(total_nblocks),0))
FROM pg_backend_memory_contexts WHERE name='Lab Btree Batch';
SAVEPOINT keep_session;
DECLARE cur1 NO SCROLL CURSOR FOR SELECT * FROM acct WHERE code >= 'account-code-with-long-name-' ORDER BY code;
DECLARE cur2 NO SCROLL CURSOR FOR SELECT * FROM acct WHERE code >= 'account-code-with-long-name-' ORDER BY code;
DECLARE cur3 NO SCROLL CURSOR FOR SELECT * FROM acct WHERE code >= 'account-code-with-long-name-' ORDER BY code;
MOVE FORWARD 2 FROM cur1;
MOVE FORWARD 3 FROM cur2;
MOVE FORWARD 4 FROM cur3;
\echo STEP pool_active
SELECT json_build_array(count(*),coalesce(sum(total_bytes),0),coalesce(sum(total_nblocks),0))
FROM pg_backend_memory_contexts WHERE name='Lab Btree Batch';
CLOSE cur2;
ROLLBACK TO SAVEPOINT keep_session;
RELEASE SAVEPOINT keep_session;
\echo STEP pool_after
SELECT json_build_array(count(*),coalesce(sum(total_bytes),0),coalesce(sum(total_nblocks),0))
FROM pg_backend_memory_contexts WHERE name='Lab Btree Batch';
\echo STEP againpool
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
EXECUTE bt_probe('account-code-with-long-name-0000000000000000000000000000000000000007',7);
