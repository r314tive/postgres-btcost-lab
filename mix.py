"""Reweight original PostgreSQL plans. All arithmetic after reading B is rational."""
import argparse
from collections import Counter
from fractions import Fraction as F
import gzip
import hashlib
import io
from itertools import combinations
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent / "snapshot"
WIDE = ("full", "any1", "prefix")
PAIR = ("cold", "hot")
BUILDS = ("base", "v2", "tail", "project", "btmiss", "center", "hedge", "locality")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def blocks(plan):
    root = plan["Plan"]
    require(root["Actual Rows"] == 1 and root["Actual Loops"] == 1, "unexpected root")
    return sum(root.get(f"{scope} {op} Blocks", 0)
               for scope in ("Shared", "Local") for op in ("Hit", "Read"))


def inputs():
    manifest = dict(line.split("  ", 1)[::-1] for line in
                    (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines())

    def checked(name):
        blob = (ROOT / name).read_bytes()
        require(hashlib.sha256(blob).hexdigest() == manifest[name], name)
        return blob

    with zipfile.ZipFile(io.BytesIO(checked("baseline.zip"))) as z:
        for build, expected in (("base", [9098, 9098, 10, 5]),
                                ("v1", [14, 14, 16678, 4070]),
                                ("v2", [14, 9098, 10, 5])):
            found = {}
            for name in ("wide", "inv"):
                text = z.read(f"btcost-lab/out/{build}/{name}.txt").decode()
                for match in re.finditer(r"(?m)^CASE (\w+)\s+", text):
                    plan, _ = json.JSONDecoder().raw_decode(text, match.end())
                    found[match[1]] = blocks(plan[0])
            require([found[q] for q in WIDE + ("inv_dirty",)] == expected, build)

    frozen = json.loads(checked("frozen.json"))
    require(set(frozen["versions"]) == set(BUILDS), "unexpected builds")
    for build, digest in frozen["hashes"].items():
        require(hashlib.sha256(checked(build + ".patch")).hexdigest() == digest, build)
    loads = {}
    for i in range(2626, 2991):
        key = f"t{i:06d}"
        raw = json.loads(gzip.decompress(checked(f"records/{key}.json.gz")))
        summary = json.loads(checked(f"summaries/{key}.json"))
        require(summary["kind"] == "blind" and summary["id"] == key, key)
        require(raw["patches"] == dict(frozen["hashes"], base="9a96fa1fb5bb"), key)
        require(raw["params"] == summary["params"] and raw["block"] == summary["block"], key)
        queries = {"wide": WIDE, "versions": PAIR}[raw["params"]["family"]]
        require(set(summary["scores"]) == set(queries), key)
        costs = {}
        for q in queries:
            costs[q] = {}
            for v in BUILDS:
                measured = blocks(raw["plans"][v][q])
                score = summary["scores"][q][v]
                require(score["valid"] and measured == score["b"] > 0, (key, q, v))
                costs[q][v] = measured
        loads[key] = (costs, raw["params"]["horizon"] if "hot" in costs else "wide")
    return loads


def extreme(slopes, p):
    """Smallest dot product at fixed mass. Pass slopes in descending order for largest."""
    mass = len(slopes) * p
    k = int(mass)
    return sum(slopes[:k]) + ((mass-k)*slopes[k] if k < len(slopes) else 0)


def differences(pairs, v, ref):
    return [(x["cold"][v] - x["cold"][ref], x["hot"][v] - x["hot"][ref])
            for x in pairs]


def bounds(diff, p):
    n = len(diff)
    require(n and 0 <= p <= 1, "empty selection or invalid hot share")
    c = sum(x for x, _ in diff)
    slopes = sorted(y-x for x, y in diff)
    return tuple((F(c) + d) / n for d in
                 (extreme(slopes, p), sum(slopes)*p, extreme(slopes[::-1], p)))


def roots(diff):
    """Zero crossings for this pair of builds, including heterogeneous allocations."""
    c = sum(x for x, _ in diff)
    slopes = sorted(y-x for x, y in diff)
    require(c > 0 and c + sum(slopes) < 0, "expected opposite signs")

    def cross(order):
        value = c
        for i, slope in enumerate(order):
            if value+slope <= 0:
                return (i+F(-value, slope))/len(order)
            value += slope
        raise ValueError("no crossing")

    return cross(slopes), F(-c, sum(slopes)), cross(slopes[::-1])


def envelope(pairs):
    lines = {v: tuple(sum(x[q][v] for x in pairs) for q in PAIR) for v in BUILDS}
    cuts = {F(0), F(1)}
    for (a, b), (c, d) in combinations(lines.values(), 2):
        if b-a != d-c:
            t = F(c-a, b-a-d+c)
            if 0 < t < 1:
                cuts.add(t)
    intervals = []
    for lo, hi in zip(sorted(cuts), sorted(cuts)[1:]):
        p = (lo+hi)/2
        costs = {v: (1-p)*a+p*b for v, (a, b) in lines.items()}
        winners = tuple(v for v, cost in costs.items() if cost == min(costs.values()))
        if intervals and winners == intervals[-1][2]:
            lo = intervals.pop()[0]
        intervals.append((lo, hi, winners))
    return intervals


def verify(loads):
    pairs = [x for x, _ in loads.values() if "hot" in x]
    require(len(pairs) == 176 and sum(len(x) for x, _ in loads.values()) == 919, "coverage")
    require(all(q["project"] == q["btmiss"] for x, _ in loads.values() for q in x.values()), "delta")
    d = differences(pairs, "project", "v2")
    require(Counter((a > 0, b < 0, a == b == 0, b > 0) for a, b in d) ==
            Counter({(True, True, False, False): 89, (False, False, True, False): 83,
                     (True, False, False, True): 4}), "pair classification")
    lost = [key for key, (x, h) in loads.items() if "hot" in x and
            all(x[q]["project"] > x[q]["v2"] for q in PAIR)]
    require(lost == ["t002643", "t002808", "t002827", "t002844"], "regressions")
    require(all(loads[k][1] == "dirty" for k in lost), "cleanup state")
    require(roots(d) == (F(161, 52800), F(161, 8720), F(2209, 3872)), "roots")
    require(bounds(d, F(1, 50)) == (F(-895, 176), F(-67, 880), F(161, 176)), "bounds")
    require(envelope(pairs) == [(0, F(45, 4938), ("v2",)),
            (F(45, 4938), F(116, 3782), ("tail",)),
            (F(116, 3782), 1, BUILDS[3:])], "frontier")
    for i, p in enumerate(roots(d)):
        require(bounds(d, p)[i] == 0, "crossing")
    for p in (F(0), F(1)):
        require(len(set(bounds(d, p))) == 1, "endpoint")
    print("OK: 12 historical controls, 365 loads, 919 decisions x 8 builds, 176 pairs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot", type=F, default=F(1, 50), help="share from 0 to 1, e.g. 1/50")
    parser.add_argument("--horizon", choices=("held", "dirty", "clean"))
    parser.add_argument("--case", help="one trial ID, e.g. t002854")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.hot <= 1:
        parser.error("--hot must be in [0,1]")
    loads = inputs()
    if args.verify:
        verify(loads)
        return
    if args.case:
        if args.case not in loads:
            parser.error("unknown trial ID")
        for q, x in loads[args.case][0].items():
            print(q, x)
        return
    pairs = [x for x, h in loads.values() if "hot" in x and
             (args.horizon is None or h == args.horizon)]
    print(f"{len(pairs)} paired loads; hot share {args.hot}")
    print("build       sum(cold) sum(hot) uniform mean B")
    for v in BUILDS:
        a, b = [sum(x[q][v] for x in pairs) for q in PAIR]
        print(f"{v:12} {a:8} {b:8} {float((a+(b-a)*args.hot)/len(pairs)):12.6f}")
    print("Uniform mix, open intervals (joint minima at crossings)")
    for lo, hi, winners in envelope(pairs):
        print(f"{float(lo):.5%} .. {float(hi):.5%}  {', '.join(winners)}")
    diff = differences(pairs, "project", "v2")
    print("Mean B(project) - B(v2): minimum / uniform / maximum")
    print(" / ".join(f"{float(x):.6f}" for x in bounds(diff, args.hot)))
    if not args.horizon:
        print("Zero crossings:", *roots(diff))


if __name__ == "__main__":
    main()
