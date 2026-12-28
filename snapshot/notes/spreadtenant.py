"""Vary prefix cardinality and update fanout on the t000388 tenant fixture."""
import json
from pathlib import Path
import sys

if __package__:
    from . import tenant
else:
    import tenant

original = tenant.render
NAMES = ['base', 'cap', 'envelope', 'occupancy']
TENANTS = (2, 4, 8, 16, 64, 256)
FANOUT = (2, 16, 1999)


def jobs():
    case = json.loads((tenant.ROOT / "summaries" / "t000388.json").read_bytes())
    for k in TENANTS:
        for f in FANOUT:
            yield (f"v388-{k:03d}-f{f:04d}", case["block"],
                   dict(case["params"], tenants=k, fanout=f))


def replace_once(sql, old, new):
    if sql.count(old) != 1:
        raise ValueError(f"unexpected template for {old[:48]!r}")
    return sql.replace(old, new)


def render(p):
    k, f = p["tenants"], p["fanout"]
    if type(k) is not int or k not in TENANTS or type(f) is not int or f not in FANOUT:
        raise ValueError("unexpected tenant count or update fanout")
    if (p["n"], p["updates"], p["horizon"], p["padding"], p["bloat"]) != (
            2000, 11960, "held", 0, 0):
        raise ValueError("requires the t000388 fixture")
    sql = original(p)
    # Slots use the same order as dispersion.py: 7, 1..6, 9..2000.
    # Never touch key 8. The previous occurrence of this slot was i-f.
    start = sql.index("DO $$\nDECLARE\n    previous_ver")
    end = sql.index("END\n$$;", start) + len("END\n$$;")
    cycle = f"""DO $$
DECLARE
    slot_no int;
    key_no int;
    key_tenant int;
    previous_ver int;
    affected int;
BEGIN
    FOR i IN 1..11960 LOOP
        slot_no := (i - 1) % {f};
        key_no := CASE WHEN slot_no = 0 THEN 7
                       WHEN slot_no <= 6 THEN slot_no ELSE slot_no + 2 END;
        key_tenant := CASE WHEN key_no IN (7, 8) THEN 1 ELSE 1 + key_no % {k} END;
        previous_ver := CASE WHEN i <= {f} THEN key_no ELSE 2000 + i - {f} END;
        UPDATE acct SET ver = 2000 + i
        WHERE tenant = key_tenant AND ver = previous_ver;
        GET DIAGNOSTICS affected = ROW_COUNT;
        IF affected <> 1 THEN
            RAISE EXCEPTION 'expected one account at step %, got %', i, affected;
        END IF;
        COMMIT;
    END LOOP;
END
$$;"""
    sql = replace_once(sql, sql[start:end], cycle)

    # Invert the cycle by original key. Compare the complete live multiset in
    # both directions, including tenant ownership, before any timed queries.
    check = rf"""WITH slots AS (
    SELECT j, CASE WHEN j = 7 THEN 0 WHEN j < 7 THEN j ELSE j - 2 END AS pos
    FROM generate_series(1, 2000) AS g(j)
), expected AS (
    SELECT CASE WHEN j IN (7, 8) THEN 1 ELSE 1 + j % {k} END AS tenant,
           'account-code-with-long-name-' || lpad(j::text, 40, '0') AS code,
           CASE WHEN j = 8 OR pos >= {f} THEN j
                ELSE 2001 + pos + {f} * ((11959 - pos) / {f}) END AS ver,
           'x'::text AS pad
    FROM slots
), discrepancies AS (
    (TABLE acct EXCEPT ALL TABLE expected)
    UNION ALL
    (TABLE expected EXCEPT ALL TABLE acct)
)
SELECT 1 / ((count(*) = 0)::int) AS spread_checked FROM discrepancies \gset
"""
    sql = replace_once(sql, "SET random_page_cost", check + "SET random_page_cost")
    hot = 2001 + f * (11959 // f)
    if sql.count("7', 13960)") != 4 or sql.count("8', 8)") != 4:
        raise ValueError("unexpected hot/cold probe arguments")
    return sql.replace("7', 13960)", f"7', {hot})")


if __name__ == "__main__":
    if "--guest" in sys.argv:
        tenant.render = render
        tenant.guest_run()
    else:
        tenant.audit(versions=NAMES, prefix="spreadtenant-", gen=jobs, renderer=render)
