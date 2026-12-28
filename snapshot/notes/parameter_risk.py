"""Exact two-parameter risks in 34 archived manyproject runs. Python 3, offline."""
import argparse
from collections import Counter
from fractions import Fraction as F
import gzip
import json
from math import sqrt
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
BUILDS = ("base", "hedge", "project")
KINDS = ("prefix", "residual", "full")
KEYS = ("common", "rare")
A, U, X, I, S = "t_a", "t_u", "t_x", "t_by_id", "seq"


def line(pair, p):
    return p * pair[0] + (1 - p) * pair[1]


def regions(actions):
    """Closed intervals of optimality, including ties at a single endpoint."""
    out = {}
    for j, (c, r) in actions.items():
        low, high = F(0), F(1)
        for u, v in actions.values():
            # (c-r-u+v) p <= v-r
            a = c - r - u + v
            if a > 0:
                high = min(high, F(v - r, a))
            elif a < 0:
                low = max(low, F(v - r, a))
            elif v < r:
                high = F(-1)
        if low <= high:
            out[j] = low, high
    return out


def evaluate(actions):
    floor = tuple(map(min, zip(*actions.values())))
    ratios = {j: tuple(F(x, y) for x, y in zip(pair, floor))
              for j, pair in actions.items()}
    risk = {j: max(s) for j, s in ratios.items()}
    mm = min(risk, key=risk.get)
    assert list(risk.values()).count(risk[mm]) == 1
    # Empirical equal-weight and product identities, checked after direct MM.
    for score in (sum, lambda b: b[0] * b[1]):
        assert all(score(actions[mm]) < score(x)
                   for j, x in actions.items() if j != mm)
    hull = regions(actions)
    rhull = regions(ratios)
    assert set(hull) == set(rhull)
    # Every action outside the lower envelope in this corpus is dominated.
    for j, pair in actions.items():
        if j not in hull:
            assert any(all(x <= y for x, y in zip(s, pair)) for s in
                       (actions[k] for k in hull))
    active = [j for j, (lo, hi) in hull.items() if lo < hi]
    pareto = [j for j, b in actions.items()
              if not any(a != b and a[0] <= b[0] and a[1] <= b[1]
                         for a in actions.values())]
    assert set(pareto) == set(active)
    randomized = F(1)
    if len(active) > 1:
        assert len(active) == 2 and A in active
        other = next(j for j in active if j != A)
        u, v = risk[A] - 1, risk[other] - 1
        assert u > 0 and v > 0
        assert rhull[A][1] == v / (u + v)
        randomized += u * v / (u + v)
    return floor, hull, rhull, risk, mm, randomized


def shape(node):
    return (node["Node Type"], node.get("Index Name"),
            tuple(map(shape, node.get("Plans", ()))))


def action(node):
    if node["Node Type"] == "Seq Scan":
        return S
    if node["Node Type"] == "Bitmap Heap Scan":
        assert len(node["Plans"]) == 1
        node = node["Plans"][0]
        assert node["Node Type"] == "Bitmap Index Scan"
    return node["Index Name"]


def visits(node):
    assert node["Actual Rows"] == 1 and node["Actual Loops"] == 1
    return sum(node.get(f"{pool} {event} Blocks", 0)
               for pool in ("Local", "Shared") for event in ("Hit", "Read"))


def read_pair(record, kind, build):
    plans = record["plans"][build]
    assert len(plans) == 32
    actions = {}
    costs = {}
    for j in ("auto", A, U, X, S) + ((I,) if kind == "prefix" else ()):
        suffix = "" if j == "auto" else "_force_" + j
        c, r = (plans[kind + "_" + key + suffix]["Plan"] for key in KEYS)
        assert shape(c) == shape(r) and c["Total Cost"] == r["Total Cost"]
        pair = visits(c), visits(r)
        if j == "auto":
            chosen = action(c)
            selected = c, pair
        else:
            assert action(c) == j
            actions[j] = pair
            costs[j] = c["Total Cost"]
            if j == chosen:
                assert pair == selected[1] and shape(c) == shape(selected[0])
                assert costs[j] == selected[0]["Total Cost"]
    assert chosen in actions
    return chosen, actions, costs


def model(rec):
    """Column-level values, before the C guards on any specific index path."""
    t = rec["params"]
    n, d = t["n"], t["distinct"]
    c, r = t["common"], t["rare"]
    q, rem = divmod(n - c - r, d - 2)
    assert q >= 1
    h = F(c*c + r*r + rem*(q+1)**2 + (d-2-rem)*q*q, n)
    stat = next(s for s in rec["stats"] if s["attname"] == "a")
    nd = stat["n_distinct"]
    assert abs((nd if nd > 0 else -nd * n) - d) < 0.01
    assert stat["null_frac"] == 0
    fs = [struct.unpack("f", struct.pack("f", f))[0]
          for f in stat["most_common_freqs"]]
    sq = sum(f*f for f in fs)
    if d > len(fs):
        sq += (1 - sum(fs))**2 / (d - len(fs))
    mean, est = n/d, n*sq
    x0 = sqrt(mean * est)
    cap = min(x0, d)
    proj = cap if cap > mean + 0.5 else mean
    hedge = min(x0, sqrt(n))
    if hedge <= mean + 0.5:
        hedge = mean
    return mean, float(h), est, x0, hedge, proj


def load():
    paths = sorted((ROOT / "evidence").glob("manyproject-*.json.gz"))
    assert len(paths) == 34
    nchanged = 0
    for path in paths:
        tag = path.name[len("manyproject-"):-len(".json.gz")]
        rec = json.loads(gzip.decompress(path.read_bytes()))
        assert rec["analyzer"]["version"] == "widecap"
        assert rec["params"]["mode"] == "generic"
        assert rec["pin"] == 0 and set(rec["plans"]) == set(BUILDS)
        scalar = model(rec)
        for kind in KINDS:
            pick, ctrl, costs, results = {}, {}, {}, {}
            for v in BUILDS:
                pick[v], ctrl[v], costs[v] = read_pair(rec, kind, v)
                results[v] = evaluate(ctrl[v])
            for i in [0, 1]:
                nchanged += len({tuple((j, pair[i]) for j, pair in d.items())
                                 for d in ctrl.values()}) > 1
            floor, hull, rhull, risk, mm, mixed = results["project"]
            d = ctrl["project"]
            for v in BUILDS:
                f, h, hrel, _, m, mix = results[v]
                assert (floor, hull, rhull, mm, mixed) == (f, h, hrel, m, mix)
                assert ctrl[v][pick[v]] == d[pick[v]]
                assert all(ctrl[v][j] == d[j] for j in hull)
            yield dict(tag=tag, kind=kind, params=rec["params"], scalar=scalar,
                       costs=costs, pick=pick, d=d, floor=floor, hull=hull,
                       rhull=rhull, risk=risk, mm=mm, mixed=mixed)
    assert nchanged == 16


def vector(row, rule):
    if rule == "oracle":
        return row["floor"]
    if rule == "minimax":
        return row["d"][row["mm"]]
    return row["d"][row["pick"][rule]]


def conditional(row):
    """Mass of observed a groups, assuming the other parameters fixed per group."""
    t = row["params"]
    n, d = t["n"], t["distinct"]
    c, r = t["common"], t["rare"]
    ends = ((F(1, d), F(1, d)), (F(c, n), F(r, n)))
    p0, p1 = (a / (a + b) for a, b in ends)
    if row["kind"] == "residual" and len(row["hull"]) > 1:
        threshold = row["hull"][A][1]
        assert p0 < threshold < p1 < row["rhull"][A][1]
        t0 = n * (2 * threshold - 1)
        t1 = d * ((1 - threshold) * c - threshold * r)
        print("conditional switch to seq at lambda", t0 / (t0 + t1))
    if row["kind"] == "prefix" and t["profile"] == "skew":
        print("conditional p endpoints", p0, p1)
        for a, b in ends:
            c0, r0 = row["d"][A]
            c1, r1 = row["d"][I]
            observed = a * (c0 - c1) + b * (r0 - r1)
            print("mass", a + b, "observed advantage of id", observed,
                  "break-even hidden penalty", observed / (1 - a - b))


def compare_scalar(rows):
    """Interpolate endpoint expectations. This does not emulate cost_index."""
    counts = Counter()
    errors = []
    for row in rows:
        t = row["params"]
        c, r = t["common"], t["rare"]
        for label, x in (("pair", sqrt(c*r)), ("project", row["scalar"][-1])):
            if not r <= x <= c:
                counts[label, "outside"] += 1
                continue
            p = (x - r)/(c - r) if c > r else 0.5
            chosen = [j for j, (l, h) in row["hull"].items() if l <= p <= h]
            assert len(chosen) == 1
            ok = chosen[0] == row["mm"]
            counts[label, ok] += 1
            if not ok:
                assert row["kind"] == "prefix" and t["profile"] == "skew"
                if label == "project":
                    errors.append(row["tag"])
    assert counts == {("pair", True): 88, ("pair", False): 14,
                      ("project", True): 57, ("project", False): 3,
                      ("project", "outside"): 42}
    print("Scalar mean interpolation vs minimax", counts)
    print("Different choice on project scalar interpolation", errors)


def check_gap(rows, p):
    """Verify the 102-pair piecewise-linear project gap in the note."""
    measured = F(0)
    modeled = 395 - 136 * p
    for row in rows:
        d = row["d"]
        measured += line(vector(row, "project"), p) - min(
            line(pair, p) for pair in d.values())
        active = [j for j, (l, h) in row["hull"].items() if l < h]
        if len(active) == 1:
            continue
        assert row["params"]["profile"] == "skew"
        other = next(j for j in active if j != A)
        gc, gr = d[A][0] - d[other][0], d[other][1] - d[A][1]
        assert gc > 0 and gr > 0
        delta = gr - p * (gc + gr)
        modeled += max(0, -delta if other == S else delta)
    assert measured == modeled
    return measured


def summary(rows, p, title):
    totals = {}
    print(title, len(rows), "pairs at p =", p)
    for rule in (*BUILDS, "minimax", "oracle"):
        ends = tuple(map(sum, zip(*(vector(row, rule) for row in rows))))
        totals[rule] = ends
        print(rule, ends, "sum", sum(ends), "expected", line(ends, p), end=" ")
        if rule in BUILDS:
            wins = Counter(r["kind"] for r in rows if r["pick"][rule] == r["mm"])
            rmax = max(r["risk"][r["pick"][rule]] for r in rows)
            print("MM wins", dict(wins), "max R", rmax)
        else:
            print()
    best = sum(min(line(b, p) for b in r["d"].values()) for r in rows)
    print("best fixed path per pair at p", best, "build regions", regions(
          {v: totals[v] for v in BUILDS}))
    return totals


def shared_rate(rows):
    """Optimize maximum of the two ratios of sums for one shared p."""
    frontier = {(0, 0): ()}
    for r in rows:
        # A dominated partial sum cannot improve after adding the same suffix.
        candidates = {(u + c, v + b): trace + (j,)
                      for (u, v), trace in frontier.items()
                      for j, (c, b) in r["d"].items()}
        frontier, best = {}, None
        for u, v in sorted(candidates):
            if best is None or v < best:
                frontier[u, v] = candidates[u, v]
                best = v
    floor = tuple(map(sum, zip(*(r["floor"] for r in rows))))
    def loss(ends):
        return max(F(x, y) for x, y in zip(ends, floor))
    best = min(frontier, key=loss)
    assert len(frontier) == 244 and best == (62369, 4989)
    print("Shared p aggregate frontier", len(frontier), best, loss(best))
    print("One optimal selection, differences from local minimax",
          [(r["tag"], r["kind"], j) for r, j in zip(rows, frontier[best])
           if r["mm"] != j])
    for rule in (*BUILDS, "minimax"):
        print(rule, "shared p worst ratio of sums",
              loss(map(sum, zip(*(vector(r, rule) for r in rows)))))


def independent_rates(rows, rule):
    """Certify the exact root of sum_s min_j max_i(B_sji - t*m_si)."""
    t = F(1)
    seen = set()
    while t not in seen:
        seen.add(t)
        numerator = denominator = 0
        for r in rows:
            choices = r["d"].values() if rule == "free" else [vector(r, rule)]
            _, u, v = min(max((x - t*y, x, y) for x, y in zip(b, r["floor"]))
                          for b in choices)
            numerator += u
            denominator += v
        if numerator == t * denominator:
            return t
        t = F(numerator, denominator)
    raise ArithmeticError("No exact root found by affine updates")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p", type=F, default=F(1, 2), help="common key probability")
    parser.add_argument("--detail", action="store_true", help="print all 102 pairs")
    args = parser.parse_args()
    p = args.p
    if not 0 <= p <= 1:
        parser.error("p outside [0,1]")
    rows = list(load())
    assert len(rows) == 102
    compare_scalar(rows)
    print("Nondominated alternatives by pair", Counter(
          sum(lo < hi for lo, hi in r["hull"].values()) for r in rows))
    totals = summary(rows, p, "all")
    assert totals == {"base": (83194, 5056), "hedge": (64393, 5395),
                      "project": (53923, 5543), "minimax": (53664, 5148),
                      "oracle": (53634, 4247)}
    for new in (False, True):
        group = [r for r in rows if r["tag"].startswith("new-") == new]
        summary(group, p, "new" if new else "original")
    for profile in ("uniform", "skew", "sparse"):
        group = [r for r in rows if r["params"]["profile"] == profile]
        summary(group, p, profile)
    errors = [r for r in rows if r["pick"]["project"] != r["mm"]]
    assert len(errors) == 20
    assert all(r["params"]["profile"] == "sparse" for r in errors)
    assert sum(r["pick"]["project"] not in r["hull"] for r in errors) == 18
    print("Project excess B by kind vs MM")
    for kind in KINDS:
        subset = [r for r in rows if r["kind"] == kind]
        for high, low in (("project", "minimax"), ("minimax", "oracle")):
            diff = [tuple(x-y for x, y in zip(vector(r, high), vector(r, low)))
                    for r in subset]
            print(kind, high, "minus", low, tuple(map(sum, zip(*diff))))
    cuts = {v for r in rows for interval in r["hull"].values() for v in interval}
    for v in cuts:
        check_gap(rows, v)
    print("Project excess B over best fixed choices at p", check_gap(rows, p))
    print("Maximum expected minimax R with randomization", max(r["mixed"] for r in rows))
    for metric in ("hull", "rhull"):
        intervals = [r[metric][r["mm"]] for r in rows]
        print("All MM actions optimal on", metric,
              max(l for l, h in intervals), min(h for l, h in intervals))
    shared_rate(rows)
    risks = {v: independent_rates(rows, v) for v in (*BUILDS, "minimax", "free")}
    assert risks["minimax"] == risks["free"] == F(5027, 4126)
    print("Separate p by pair, worst ratio of sums", risks)
    for row in rows:
        if not args.detail:
            continue
        if row["kind"] == "prefix":
            print(row["tag"], "A H Hhat x0 hedge project", *(round(z, 6) for z in row["scalar"]))
            print("prefix costs (a,id)", {v: (c[A], c[I]) for v, c in row["costs"].items()})
        print(row["kind"], row["pick"], row["d"])
        print("MM", row["mm"], row["risk"][row["mm"]], "randomized", row["mixed"])
        for j, (lo, hi) in row["hull"].items():
            lrel, hrel = row["rhull"][j]
            print(j, f"B:[{lo},{hi}]", f"R:[{lrel},{hrel}]", "best at p" if lo <= p <= hi else "")
        conditional(row)


if __name__ == "__main__":
    main()
