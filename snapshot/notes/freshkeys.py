"""Fixed, inline-value transfer cases for the stock ANALYZE / skew protocol.

The two probes are always id=1 and id=n. Within each profile pair, swapping
two ids in tenant 1 changes the first requested frequency without moving the
heavy group or changing a, b, c, s, tenant_id or the insertion order.
"""
import sys

if __package__:
    from . import manykeys, skew
else:
    import manykeys, skew

NAMES = ["base", "center", "project", "plainmix", "mixfast"]
PREFIX = "fresh-"

# block KiB, n, distinct a, tenants, byte width, peak %, rpc, shuffle seed.
# The 12 settings are fixed before executing the series. In every setting
# peak_rows % tenants == 0, so rows 1 and peak_rows+1 share a tenant.
DESIGN = (
    (8,  12000,  135,   1,   48, 10, 1.1, .173),
    (32, 18000, 1450, 180,   48, 30, 4,   .289),
    (8,  21000, 3750, 300,   48, 80, 4,   .391),
    (32, 11000,  350,  55,   48, 10, 1.1, .478),
    (32, 16000,  220,   8,  320, 10, 4,   .523),
    (8,  15000, 1320, 125,  320, 30, 1.1, .658),
    (32, 20000, 3207, 250,  320, 80, 1.1, .748),
    (8,  18400, 2300, 230,  320, 30, 4,   .855),
    (8,  17500, 3333, 250, 1000, 10, 4,   .912),
    (32, 12600,  612,  14, 1000, 30, 1.1, .059),
    (8,  10200,  428,  60, 1000, 80, 1.1, .264),
    (32, 19500, 3680, 195, 1000, 80, 4,   .415),
)
CUSTOM_CONTROLS = (1, 6, 12)


def jobs():
    for j, (block, n, d, k, w, percent, rpc, seed) in enumerate(DESIGN, 1):
        peak = n * percent // 100
        modes = ("generic", "custom") if j in CUSTOM_CONTROLS else ("generic",)
        for mode in modes:
            for profile in ("skew", "sparse"):
                p = dict(family="skew", n=n, distinct=d, tenants=k, width=w, seed=seed,
                         mode=mode, rpc=rpc, profile=profile, p_peak=percent / 100,
                         peak_rows=peak, common=peak if profile == "skew" else 2, rare=1)
                tag = f"s{j:02d}-b{block}-w{w}-d{d:04d}-p{percent}-{profile}-{mode[0]}"
                yield tag, block, p


def render(p):
    n, d, k, w = (p[key] for key in ("n", "distinct", "tenants", "width"))
    peak = p["peak_rows"]
    sparse = p["profile"] == "sparse"
    if (p["profile"] not in ("skew", "sparse") or p["rare"] != 1
            or p["common"] != (2 if sparse else peak)
            or w not in (48, 320, 1000) or p["p_peak"] not in (.1, .3, .8)
            or peak != round(n * p["p_peak"]) or peak % k or not 4 <= d <= 10000):
        raise ValueError("invalid inline transfer case")

    # Reserve label 0 for the peak, label 1 for two rows and d-1 for the
    # singleton. Divide all remaining rows evenly among labels 2 through d-2.
    q, remainder = divmod(n - peak - 3, d - 3)
    if q < 1:
        raise ValueError("not enough rows to populate the entire domain")
    edge = peak + 2 + remainder * (q + 1)

    # Reuse manykeys' schema, shuffled row source, generated column, original
    # unique (a,b,c) index and 32 probes. No parent module globals are changed.
    template = dict(p, width=1090, distinct=4, profile="sparse", common=2, rare=1)
    load, probe = manykeys.render(template)
    swap = manykeys.replace_once
    load = swap(load, "repeat(md5(g::text),36),1090)", f"repeat(md5(g::text),36),{w})")
    if sparse:
        key = f"CASE WHEN i=1 THEN {peak+1} WHEN i={peak+1} THEN 1 ELSE i END"
        load = swap(load, "SELECT i,CASE WHEN i IN", f"SELECT {key},CASE WHEN i IN")
    start = load.index("           CASE WHEN i <=")
    stop = load.index("    FROM ids\n", start)
    load = swap(load, load[start:stop], f"""           CASE WHEN i <= {peak} THEN 0
                WHEN i <= {peak+2} THEN 1
                WHEN i = {n} THEN {d-1}
                WHEN i <= {edge} THEN 2 + (i - {peak+3}) / {q+1}
                ELSE {2+remainder} + (i - {edge+1}) / {q} END AS g
""")
    # Check every group, both endpoint memberships and the unqueried peak
    # independently of the CASE expression that assigned the group labels.
    start = load.index("           (CASE WHEN g=0")
    stop = load.index("), discrepancies AS", start)
    load = swap(load, load[start:stop], f"""           (CASE WHEN g=0 THEN {peak} WHEN g=1 THEN 2
                 WHEN g={d-1} THEN 1 WHEN g<={1+remainder} THEN {q+1}
                 ELSE {q} END)::bigint AS freq
    FROM generate_series(0,{d-1}) AS labels(g)
""")
    load = swap(load, "count(DISTINCT a)=4 AND count(DISTINCT s)=4",
                f"count(DISTINCT a)={d} AND count(DISTINCT s)={d}")
    load = swap(load, "min(octet_length(a))=1090 AND max(octet_length(a))=1090",
                f"min(octet_length(a))={w} AND max(octet_length(a))={w}")
    first, other = ("A0001", "A0000") if sparse else ("A0000", "A0001")
    load = swap(load, "WHERE id=1 AND tenant_id=1 AND s='A0000')=1",
                f"WHERE id=1 AND tenant_id=1 AND s='{first}')=1\n"
                f"    AND count(*) FILTER (WHERE id={peak+1} AND tenant_id=1 AND s='{other}')=1")
    load = swap(load, "AND s='A0003')=1", f"AND s='A{d-1:04d}')=1")
    return load, probe


if __name__ == "__main__":
    if "--guest" in sys.argv:
        skew.render = render
        skew.guest_run()
    else:
        skew.audit(NAMES, PREFIX, jobs, render)
