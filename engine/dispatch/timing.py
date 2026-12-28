"""Time repeated generic EXECUTE with the original Workbench controls intact.

Use uninstrumented builds. The timed interval includes SPI dispatch, parsing
EXECUTE, plan lookup, executor work, receiving the row and its value checks.
Discard warmups. One cluster supplies one observation per key. Batches inside
a cluster are subsamples, not independent trials. The initial EXPLAINs can
already change LP_DEAD, so use the open writer to measure persistent pressure.
"""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "budget"))
import workloads


ORDER = (7, 8, 8, 7, 7, 8)
N = 500
WARM = 32

BLOCK = r"""
SET LOCAL client_min_messages = warning;
DO $timer$
DECLARE
    seq integer[] := ARRAY[7,8,7,8,8,7,7,8];
    n constant integer := 500;
    warm constant integer := 32;
    k integer;
    key_text text;
    cmd text;
    got record;
    t timestamptz;
    us double precision;
    g0 bigint;
    g1 bigint;
    c bigint;
    u oid := 'acct_u'::regclass;
    v oid := 'acct_ver'::regclass;
    su bigint;
    sv bigint;
    tu bigint;
    tv bigint;
    samples jsonb := '[]'::jsonb;
BEGIN
    SELECT generic_plans,custom_plans INTO STRICT g0,c
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF g0<>2 OR c<>0 THEN RAISE EXCEPTION 'expected two generic uses'; END IF;
    FOR j IN 1..array_length(seq,1) LOOP
        k:=seq[j];
        key_text:='account-code-with-long-name-'||lpad(k::text,40,'0');
        cmd:=format('EXECUTE bt_probe(%L, %s)',key_text,k);
        su:=pg_stat_get_xact_idx_numscans(u);
        sv:=pg_stat_get_xact_idx_numscans(v);
        tu:=pg_stat_get_xact_idx_tuples_returned(u);
        tv:=pg_stat_get_xact_idx_tuples_returned(v);
        t:=clock_timestamp();
        FOR i IN 1..(CASE WHEN j<=2 THEN warm ELSE n END) LOOP
            EXECUTE cmd INTO STRICT got;
            IF got.ver IS DISTINCT FROM k OR got.code IS DISTINCT FROM key_text
                OR got.tenant IS DISTINCT FROM 1 OR got.pad IS DISTINCT FROM 'x' THEN
                RAISE EXCEPTION 'incorrect row on key %',k;
            END IF;
        END LOOP;
        us:=1e6*extract(epoch FROM clock_timestamp()-t)/n;
        IF j>2 THEN
            samples:=samples||jsonb_build_object(
                'key',k,'us',us,
                'u_scans',pg_stat_get_xact_idx_numscans(u)-su,
                'v_scans',pg_stat_get_xact_idx_numscans(v)-sv,
                'u_tids',pg_stat_get_xact_idx_tuples_returned(u)-tu,
                'v_tids',pg_stat_get_xact_idx_tuples_returned(v)-tv);
        END IF;
    END LOOP;
    SELECT generic_plans,custom_plans INTO STRICT g1,c
      FROM pg_prepared_statements WHERE name='bt_probe';
    IF g1<>g0+2*warm+6*n OR c<>0 THEN
        RAISE EXCEPTION 'generic use count mismatch % % %',g0,g1,c;
    END IF;
    PERFORM set_config('lab.bt_timing',jsonb_build_object(
         'n',n,'warm',warm,'before',g0,'after',g1,'custom',c,'batches',samples)::text,true);
END
$timer$;
\echo STEP bench
SELECT current_setting('lab.bt_timing')::json;
"""


def cells():
    cases = workloads.twins((("silent",1061),))
    sources = {"key6": cases["silent-pinned-key6.sql"],
               "key7": cases["silent-pinned-key7.sql"],
               "live": workloads.concurrent("between")}
    marker = workloads.END.encode()
    result = {}
    for arm, body in sources.items():
        if body.count(marker) != 3 or b"force_generic_plan" not in body:
            raise ValueError(arm)
        result[f"timed-pinned-{arm}.sql"] = body.replace(marker, BLOCK.encode()+marker, 1)
    return result


def means(bench):
    """Validate STEP bench, then return {7: mean_us_7, 8: mean_us_8}."""
    if [bench[k] for k in ("before","after","custom","warm","n")] != [
            2, 2+2*WARM+len(ORDER)*N, 0, WARM, N]:
        raise ValueError("execution counts")
    batches = bench["batches"]
    if tuple(b["key"] for b in batches) != ORDER:
        raise ValueError("batch order")
    for b in batches:
        if not math.isfinite(b["us"]) or b["us"] <= 0:
            raise ValueError("elapsed time")
        for field in ("u_scans","v_scans","u_tids","v_tids"):
            if type(b[field]) is not int or b[field] < 0:
                raise ValueError(field)
    return {k:sum(b["us"] for b in batches if b["key"] == k)/ORDER.count(k) for k in (7,8)}


if __name__ == "__main__":
    workloads.design.save(cells(), Path(sys.argv[1])/"timing")
