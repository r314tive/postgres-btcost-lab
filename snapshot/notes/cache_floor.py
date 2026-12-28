"""Exact auto-price intervals on the 18 archived cache_all fixtures. No server."""
from collections import Counter, namedtuple
from fractions import Fraction as F

if __package__:
    from . import cache_all as lab
else:
    import cache_all as lab

BUILDS, HIST = lab.NAMES, lab.r.STARTS
AUTO, CUSTOM, GENERIC = lab.c.MODES
Row = namedtuple("Row", "lo hi build path calls total worst")


def cost(q):
    return F(str(q["cost"]))


def total(seq):
    return sum(q["b"] for q in seq)


def examine(tag, g):
    limits, prices, paths, gaps = {}, {}, {}, []
    oracle = route = forced = peak = 0
    empirical = {}
    seen = {}
    for h in HIST:
        custom = g["base", CUSTOM, h]
        forced += total(custom)
        limits[h] = [5 + sum(map(cost, custom[:n])) / n for n in range(5, 25)]
        for i, a in enumerate(custom):
            key = a["key"]
            alts = [g[v, GENERIC, h][i] for v in BUILDS]
            assert all(b["key"] == key for b in alts)
            oracle += min(q["b"] for q in [a] + alts)
            route += a["b"] if key == "peak" else g["base", GENERIC, h][i]["b"]
            peak += key == "peak"
            assert a["b"] == min(q["b"] for q in [a] + alts)
            for v, q in zip(("custom",) + tuple(BUILDS), [a] + alts):
                triple = (cost(q), q["path"], q["b"])
                assert seen.setdefault((v, key), triple) == triple
                if v == "custom":
                    prices[key] = cost(q)
                else:
                    assert paths.setdefault(v, (q["path"], cost(q))) == (q["path"], cost(q))
    assert forced == oracle == route and peak == 90
    assert prices["rare"] == prices["absent"] <= prices["peak"]
    L, T = prices["rare"] + 5, prices["peak"] + 5
    cuts = sorted({F(0)} | {s for ys in limits.values() for s in ys})
    rows = []
    for lo, hi in zip(cuts, cuts[1:] + [None]):
        # A first accepted generic freezes the custom mean.
        stops = {h: next((n for n, z in enumerate(ys, 5) if z > lo), 25)
                 for h, ys in limits.items()}
        for v in BUILDS:
            costs = []
            for h, n in stops.items():
                c, a = g["base", CUSTOM, h], g[v, GENERIC, h]
                costs.append((total(c[:n]) + total(a[n:]), total(c), h))
            rows.append(Row(lo, hi, v, paths[v][0], 225 - sum(stops.values()),
                            sum(b for b, _, _ in costs),
                            max(F(b, k) for b, k, _ in costs)))
    for v in BUILDS:
        G = paths[v][1]
        r, = (z for z in rows if z.build == v and z.lo <= G and (z.hi is None or G < z.hi))
        actual = sum(total(g[v, AUTO, h]) for h in HIST)
        assert r.total == actual and r.calls == sum(g[v, AUTO, h][-1]["generic"] for h in HIST)
        empirical[v] = r
        for h in HIST:
            for t in limits[h]:
                gaps.append(abs(t-G))
                if G < t:
                    break
    active = [r for r in rows if r.calls]
    minimum = min(r.total for r in active)
    risk = min(r.worst for r in active)
    best = [r for r in active if r.total == minimum]
    path, = {r.path for r in best}
    low_b = min(r.lo for r in best)
    low_r = min(r.lo for r in active if r.worst == risk)
    assert min(r.total for r in rows) == forced and min(r.worst for r in rows) == 1
    for r in rows:
        assert (r.total == forced) == (r.worst == 1) == (L == T or r.lo >= T)
    assert all(r.calls > 0 for r in empirical.values())
    assert all(r.calls == 180 for r in rows if r.lo < L)
    for r in active:
        assert (r.total == minimum) == (r.path == path and r.lo >= low_b)
        assert (r.worst == risk) == (r.path == path and r.lo >= low_r)
    if T > L:
        alpha, beta = ((F(3, 5), F(1, 5)) if path == "t_by_id"
                       else (F(19, 24), F(3, 8)))
        assert (low_b - L, low_r - L) == (alpha*(T-L), beta*(T-L))
        b = lambda key: seen[best[0].build, key][2] - seen["custom", key][2]
        extra = 13*b("rare") + 12*b("absent") + 35*b("peak")
        assert minimum == forced + extra
    else:
        assert low_b == low_r == 0 and minimum == forced
    measured = min(r.total for r in empirical.values())
    assert min(r.worst for r in empirical.values()) == risk
    return dict(tag=tag[:3], T=T, L=L, forced=forced, oracle=oracle, route=route,
                path=path, minb=minimum, risk=risk, low_b=low_b, low_r=low_r,
                measured=measured, gap=min(gaps), rows=rows)


def common_active(tables):
    # For any fixed plan, replacing more custom calls cannot save B here.
    T = min(t["T"] for t in tables)
    totals, ratios, choices = [], [], []
    for t in tables:
        at_end = [r for r in t["rows"] if r.lo < T and (r.hi is None or r.hi >= T)]
        assert len(at_end) == len(BUILDS) and all(r.calls for r in at_end)
        totals.append(min(r.total for r in at_end))
        ratios.append(min(r.worst for r in at_end))
        choices.append(at_end)
    lower, lower_r = [], []
    for t, b in zip(tables, totals):
        lower.append(min(r.lo for r in t["rows"] if r.lo < T and r.total == b))
        lower_r.append(min(r.lo for r in t["rows"] if r.lo < T and r.worst <= max(ratios)))
    sum_at_mm = sum(min(r.total for r in rs if r.worst <= max(ratios)) for rs in choices)
    mm_at_sum = max(min(r.worst for r in rs if r.total == b) for rs, b in zip(choices, totals))
    print("common G active, sum-optimal interval / B / R",
          max(lower), T, sum(totals), mm_at_sum)
    print("common G active, ratio-optimal interval / R / B",
          max(lower_r), T, max(ratios), sum_at_mm)
    assert sum(totals) == 588805 and max(ratios) == F(61793, 2393)

def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    tables = []
    summary = Counter()
    ratios = Counter()
    zero_loss = Counter()
    for tag, _, g in lab.cases():
        t = examine(tag, g)
        tables.append(t)
        zero_loss["scalar"] += max(z.calls for z in t["rows"] if z.total == t["forced"])
        matches = Counter()
        for h in HIST:
            for i, q in enumerate(g["base", CUSTOM, h]):
                winners = [v for v in BUILDS if g[v, GENERIC, h][i]["b"] == q["b"]]
                matches.update(winners)
                zero_loss["any"] += bool(winners)
                zero_loss["simple"] += q["key"] != "peak"
                zero_loss["simple after five"] += i >= 5 and q["key"] != "peak"
        zero_loss["fixed"] += max(matches.values())
        for v in BUILDS:
            for m in (AUTO, CUSTOM, GENERIC):
                for h in HIST:
                    seq = g[v, m, h]
                    summary[v, m, "B"] += total(seq)
                    summary[v, m, "generic"] += seq[-1]["generic"]
                    summary[v, m, "ms"] += sum(F(str(r["planning_ms"])) for r in seq)
                    ratios[v, m] = max(ratios[v, m], F(total(seq), total(g["base", CUSTOM, h])))
    assert len(tables) == 18
    print("table C_low+5 T custom path lower_B lower_R active_B active_R observed_min_B")
    for t in tables:
        print(t["tag"], float(t["L"]), float(t["T"]), t["forced"],
              t["path"], t["low_b"], t["low_r"], t["minb"], t["risk"], t["measured"])
    totals = {k: sum(t[k] for t in tables)
              for k in ("forced", "oracle", "route", "minb", "measured")}
    assert totals == dict(forced=120399, oracle=120399, route=120399,
                          minb=346658, measured=396855)
    print("totals", totals, "max active R", max(t["risk"] for t in tables))
    print("generic calls at oracle B", zero_loss)
    assert zero_loss == {"scalar": 360, "any": 3690, "fixed": 2610,
                         "simple": 2430, "simple after five": 1962}
    print("common G for zero loss >=", max(t["T"] for t in tables if t["T"] != t["L"]))
    common_active(tables)
    print("minimum absolute empirical margin", min(t["gap"] for t in tables))
    for v in BUILDS:
        for m in (AUTO, CUSTOM, GENERIC):
            print(v, m, summary[v, m, "B"], summary[v, m, "generic"], ratios[v, m],
                  "planning_ms", float(summary[v, m, "ms"]))


if __name__ == "__main__":
    main()
