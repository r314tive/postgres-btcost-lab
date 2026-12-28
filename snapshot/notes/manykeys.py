"""Stress broad-value costing with controlled frequencies at both probe keys."""
import sys

if __package__:
    from . import skew
else:
    import skew

original = skew.render
NAMES = ["base", "locality", "suffix", "center"]
PREFIX = "manykeys-"
DISTINCT = (4, 64, 512, 3000)
PROFILES = ("uniform", "skew", "sparse")


def frequencies(n, d, profile):
    """Return frequencies of the two probed groups, at id 1 and id n."""
    if d not in DISTINCT or profile not in PROFILES or n % d:
        raise ValueError("unexpected manykeys design")
    if profile == "uniform":
        return n // d, n // d
    if profile == "skew":
        return 3 * n // 4, 1
    # Keep the original label 'common' for the first probe even when rare.
    return 2, 1


def jobs():
    for d in DISTINCT:
        n = 15000 if d == 3000 else 15360
        designs = [(8, "custom")]
        if d in (64, 3000):
            designs.extend([(8, "generic"), (32, "custom")])
        for profile in PROFILES:
            common, rare = frequencies(n, d, profile)
            for block, mode in designs:
                p = dict(family="skew", n=n, distinct=d, profile=profile,
                         common=common, rare=rare, tenants=128, width=1090,
                         seed=.442, mode=mode, rpc=4)
                yield f"b{block}-d{d:04d}-{profile}-{mode[0]}", block, p


def replace_once(sql, old, new):
    if sql.count(old) != 1:
        raise ValueError(f"skew template changed near {old[:48]!r}")
    return sql.replace(old, new)


def render(p):
    n, d, k, w = p["n"], p["distinct"], p["tenants"], p["width"]
    first, last = frequencies(n, d, p["profile"])
    if w != 1090 or (p["common"], p["rare"]) != (first, last):
        raise ValueError("inconsistent manykeys frequencies or width")
    # Allocate the two chosen groups first. Each of the remaining d-2 groups
    # has q or q+1 contiguous ids. The parent shuffles the physical heap order.
    q, remainder = divmod(n - first - last, d - 2)
    if q < 1:
        raise ValueError("too few rows for the middle groups")
    cut = first + remainder * (q + 1)
    load, probe = original(p)
    load = replace_once(load, "b text,c text)",
                        "b text,c text,s text GENERATED ALWAYS AS (left(a,5)) STORED)")
    load = replace_once(load, "INSERT INTO t\n", "INSERT INTO t(id,tenant_id,a,b,c)\n")
    old_key = (f"CASE WHEN i<={n-last} THEN 'A0'||left(repeat(md5('0'),36),{w-2}) "
               f"ELSE 'A1'||left(repeat(md5('1'),36),{w-2}) END")
    new_key = "left('A'||lpad(g::text,4,'0')||repeat(md5(g::text),36),1090)"
    load = replace_once(load, old_key, new_key)
    load = replace_once(load, "FROM ids ORDER BY pos;", f"""FROM (
    SELECT i, pos,
           CASE WHEN i <= {first} THEN 0
                WHEN i > {n-last} THEN {d-1}
                WHEN i <= {cut} THEN 1 + (i - {first+1}) / {q+1}
                ELSE {1+remainder} + (i - {cut+1}) / {q} END AS g
    FROM ids
) AS keyed ORDER BY pos;""")
    # Keep the unique index on (a,b,c) in force during INSERT. Check the
    # full histogram independently of the integer division used for loading.
    marker = "VACUUM (ANALYZE) t;\n"
    if load.count(marker) != 1:
        raise ValueError("expected one terminal VACUUM")
    load = load.split(marker)[0] + marker + rf"""WITH observed AS (
    SELECT s, count(*) AS freq FROM t GROUP BY s
), expected AS (
    SELECT 'A'||lpad(g::text,4,'0') AS s,
           (CASE WHEN g=0 THEN {first} WHEN g={d-1} THEN {last}
                 WHEN g<={remainder} THEN {q+1} ELSE {q} END)::bigint AS freq
    FROM generate_series(0,{d-1}) AS labels(g)
), discrepancies AS (
    (TABLE observed EXCEPT ALL TABLE expected)
    UNION ALL
    (TABLE expected EXCEPT ALL TABLE observed)
)
SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n} AND count(DISTINCT c)={n}
    AND count(DISTINCT tenant_id)={k} AND count(DISTINCT a)={d} AND count(DISTINCT s)={d}
    AND min(octet_length(a))=1090 AND max(octet_length(a))=1090
    AND bool_and(s=left(a,5))
    AND count(*) FILTER (WHERE id=1 AND tenant_id=1 AND s='A0000')=1
    AND count(*) FILTER (WHERE id={n} AND tenant_id=1 AND s='A{d-1:04d}')=1
    AND NOT EXISTS (SELECT 1 FROM discrepancies))::int) AS verified FROM t \gset
"""
    if probe.count("\\echo CASE ") != 32:
        raise ValueError("expected 32 plans")
    return "SET synchronous_commit = on;\n" + load, probe


if __name__ == "__main__":
    if "--guest" in sys.argv:
        skew.render = render
        skew.guest_run()
    else:
        skew.audit(NAMES, PREFIX, jobs, render)
