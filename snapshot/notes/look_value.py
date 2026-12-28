"""Value of a bounded planning probe on archived controls. Does not launch PG."""
import argparse
from fractions import Fraction as F
import math

if __package__:
    from . import growth_swap as swap, growth_twins as twin
else:
    import growth_swap as swap, growth_twins as twin

A, I = "key", "id"
CASES = ("target", "old", "absent")


def blocks(record):
    return sum(record[pool + " " + event + " Blocks"]
               for pool in ("Shared", "Local") for event in ("Hit", "Read"))


def check_planning(x):
    for part in x["parts"]:
        for label, doc in zip(x["labels"], part["plans"], strict=True):
            if label[0] in (A, I, "custom", "generic") or (
                    label[0] == "run" and part["v"] == "base"):
                assert blocks(doc["Planning"]) == 0


def interval(d, e, h, fn, fp):
    """Open interval of X prevalence with strict savings over both fixed paths."""
    if h >= d * e * (1 - fn - fp) / (d + e):
        return None
    lo = (h + fp * e) / ((1 - fn) * d + fp * e)
    hi = ((1 - fp) * e - h) / (fn * d + (1 - fp) * e)
    assert 0 <= lo < hi <= 1
    return lo, hi


def evaluate_pair(tag, pair, args):
    p, h, fn, fp = args.prior, args.budget, args.fn, args.fp
    (ax, ix), (ay, iy) = pair
    d, e = F(ax - ix), F(iy - ay)
    assert d > 0 and e > 0
    base = p * ix + (1-p) * ay
    evpi = min(p * d, (1-p) * e)
    loss = p * fn * d + (1-p) * fp * e
    gain = evpi - loss - h
    bounds = interval(d, e, h, fn, fp)
    assert (gain > 0) == (bounds is not None and bounds[0] < p < bounds[1])
    # Exact-rate Bayes rule may ignore or reverse the bit if it is unhelpful.
    risk_pos = min(p * (1-fn) * d, (1-p) * fp * e)
    risk_neg = min(p * fn * d, (1-p) * (1-fp) * e)
    opt = evpi - risk_pos - risk_neg - h
    assert opt >= gain
    print("  perfect probe price limit", evpi, "fixed path boundary", e/(d+e))
    print(tag, "B(A,I)", pair, "d,e", d, e, "EVPI", evpi,
          "fixed", base+evpi, "routed", base+loss+h, "gain", gain)
    print("  p interval", tuple(map(float, bounds)) if bounds else None,
          "Bayes gain if exact", opt,
          "max symmetric rate for strict savings", (evpi-h)/(p*d+(1-p)*e))
    print("  per-key error limits for expected factor", args.target,
          ((args.target-1)*ix-h)/d, ((args.target-1)*ay-h)/e)
    if tag == "b8-w320-k1-n18000":
        if evpi > loss:
            print("  break-even share within all executions", h / (evpi - loss))
        assert interval(d, e, F(4), F(1,100), F(1,100)) == (
            F(3413,301795), F(297887,301305))


def twins(args):
    n = 0
    for tag, x, out in twin.cases():
        check_planning(x)
        d, series = out["base"]
        pairs = [(d[k, A][1], d[k, I][1]) for k in "XY"]
        assert pairs == [(out["surplus"][0][k, A][1], out["surplus"][0][k, I][1])
                         for k in "XY"]
        # Multiplicities from this insert-only SQL fixture, not sampled pages.
        tid = (x["params"]["n"], 1)
        assert [min(z, 2) for z in tid] == [2, 1]
        evaluate_pair(tag, pairs, args)
        oracle = 5 * sum(min(pair) for pair in pairs)
        paid = [sum(r["b"] for r in series if r["mode"] == j) for j in (0, 2)]
        print("  XY x 5 oracle / alternating / memory", oracle, *paid)
        if tag == "b8-w320-k1-n18000":
            assert (oracle, *paid) == (60, 115, 71)
            assert pairs == [(3025, 7), (5, 3018)]
            err = 5 * (3018 * args.fn + 3013 * args.fp)
            print("  predicted XY x 5 paid 10 times / twice",
                  oracle + 10*args.budget + err, oracle + 2*args.budget + err)
        n += 1
    assert n == 6


def concentrated(losses, rate):
    """Worst expected sum if only the mean error rate within a class is bounded."""
    xs = sorted((x for x, _, _ in losses), reverse=True)
    mass = rate * len(xs)
    n = math.floor(mass)
    return sum(xs[:n]) + ((mass-n)*xs[n] if n < len(xs) else 0)


def swaps(args):
    oracle = fixed_table = fixed_a = fixed_i = 0
    hot = 0
    plans = {"base": 0, "surplus": 0}
    screen = {"t_a": [], "t_by_id": []}
    positives, negatives = [], []
    for tag, x, z in swap.cases():
        check_planning(x)
        a_sum = i_sum = m_sum = 0
        for key in CASES:
            a, i = (z["base", key, arm][1] for arm in (A, I))
            n = {"old": 1, "absent": 0,
                 "target": 4500 if x["params"]["shape"] == "text" else 1}[key]
            assert (n >= 2) == (i < a) and i != a
            assert z["base", key, "custom"][0] == "t_a"
            screen[z["surplus", key, "custom"][0]].append((a, i))
            hot += n >= 2
            (positives if i < a else negatives).append((abs(a-i), tag, key))
            a_sum += a
            i_sum += i
            m_sum += min(a, i)
            for v in plans:
                b = z[v, key, "custom"][1]
                assert b == z[v, key, "generic"][1]
                plans[v] += b
        if min(a_sum, i_sum) != m_sum:
            print("  table with positive VOI", tag, a_sum, i_sum, m_sum)
        fixed_table += min(a_sum, i_sum)
        fixed_a += a_sum
        fixed_i += i_sum
        oracle += m_sum
    n = len(positives) + len(negatives)
    assert (n, hot, oracle, fixed_table, fixed_a, fixed_i) == (60, 4, 502, 912, 3224, 22841)
    assert plans == {"base": 3224, "surplus": 2657}
    u = sum(z[0] for z in positives)
    v = sum(z[0] for z in negatives)
    assert (u, v) == (2722, 22339)
    print("swap oracle / per-table best / fixed A / fixed I / observed", oracle,
          fixed_table, fixed_a, fixed_i, plans)
    print("swap sums of wrong-path excess", u, v, "worst single FP",
          [row for row in negatives if row[0] == max(negatives)[0]])
    bound = oracle + n*args.budget + u*args.fn + v*args.fp
    print("swap expected upper bound", bound)
    worst = oracle + n*args.budget + concentrated(positives, args.fn) + concentrated(negatives, args.fp)
    print("swap expected upper bound with class averages only", worst)
    assert worst >= bound
    critical = F(170, 260992)
    assert concentrated(positives, critical) + concentrated(negatives, critical) == 170
    assert concentrated(positives, F(1,100)) + concentrated(negatives, F(1,100)) == F(260992,100)
    for name, ref in [("A", fixed_a), ("surplus", plans["surplus"]), ("table", fixed_table)]:
        print("  comparator", name, "max perfect budget", F(ref-oracle, n),
              "max symmetric rate", (ref-oracle-n*args.budget)/(u+v))
    screened = 0
    for path, group in screen.items():
        m = sum(min(a, i) for a, i in group)
        d = sum(max(0, a-i) for a, i in group)
        e = sum(max(0, i-a) for a, i in group)
        assert (len(group), m, d, e) == ((21, 189, 1692, 1125) if path == "t_by_id"
                                        else (39, 313, 1030, 21214))
        keep = e if path == "t_by_id" else d
        look = len(group)*args.budget + d*args.fn + e*args.fp
        print("  pre-screen", path, len(group), "keep / look", m+keep, m+look)
        screened += m + min(keep, look)
    print("  bound with free pre-screen", screened)


def controls():
    if __package__:
        from . import probe_dead, hint_change
    else:
        import probe_dead, hint_change
    tag = "b32-w320-k30-g7"
    x, z = next((x, z) for name, x, z in probe_dead.cases() if name == tag)
    for k, expected in (("g5", (20, 20, 23, 63)), ("g7", (6001, 1, 255, 63))):
        observed = set()
        for (arm, key, _), doc in zip(x["labels"], x["parts"][0]["plans"], strict=True):
            if arm == A and key == k:
                nodes = list(probe_dead.t.nodes(doc["Plan"]))
                idx, = [n for n in nodes if n["Node Type"] == "Bitmap Index Scan"]
                heap, = [n for n in nodes if n["Node Type"] == "Bitmap Heap Scan"]
                observed.add((idx["Actual Rows"], heap["Actual Rows"],
                              z[k][A]["b"], z[k][I]["b"]))
        assert observed == {expected}
        print("retained", k, expected)
    series = next(rs for name, rs in hint_change.cases() if name == "b8-n4096")
    for stage, expected in [("init", (591, 2361)), ("param", (591, 7)), ("after", (591, 7))]:
        assert {r["ref"] for r in series if r["start"] == stage} == {expected}
        print("same a", stage, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=F, default=F(1, 2), help="share of X calls")
    parser.add_argument("--budget", type=F, default=F(4), help="extra planning B per call")
    parser.add_argument("--fn", type=F, default=F(1, 100), help="conditional miss rate")
    parser.add_argument("--fp", type=F, default=F(1, 100), help="conditional false alarm rate")
    parser.add_argument("--target", type=F, default=F(2), help="expected ratio limit by key")
    parser.add_argument("--main-only", action="store_true", help="skip the two MVCC/ID controls")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run without -O")
    if min(args.prior, args.fn, args.fp, args.budget) < 0 or max(args.prior, args.fn, args.fp) > 1 or args.target < 1:
        parser.error("probabilities in [0,1], budget >= 0, target >= 1 required")
    print("Assumed costs and probabilities", args)
    twins(args)
    swaps(args)
    if not args.main_only:
        controls()
    for denom in (3013, 18095):
        # One-sided 95% upper limit following n independent zero-error trials.
        print("zero errors to certify 1/" + str(denom),
              math.ceil(math.log(.05) / math.log1p(-1/denom)))


if __name__ == "__main__":
    main()
