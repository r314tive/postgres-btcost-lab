"""Exploratory sensitivity to where the requests land, with a fixed build."""
from fractions import Fraction as F
from itertools import product
import json

import inputs
from bounds import W, SCALE, units, fixed, counts, extreme
from evidence import require
from measure import BUILDS, CONTRASTS
from phases import save
from weights import tie


def fees():
    raw = json.loads((inputs.OLD / "tables/training-cost.json").read_bytes(), parse_float=F)
    return dict(native=0, kpool=0, kfixed=0, kplus=raw["total_s"],
                klinear=raw["total_s"] + raw["linear_seconds"])


def assignment(values, cases, builds, pct, grid=W):
    """For each ordered pair find the largest difference in time, before fees."""
    pairs = {}
    n = len(cases)
    for b, a in product(builds, repeat=2):
        points = [[(w, values[c, w, b], values[c, w, a]) for w in grid] for c in cases]
        score, x, y, witness = fixed(points, n * pct, (1, 1), True)
        require(score == x-y and sum(witness) == n*pct, "bad assignment")
        require(score == sum(values[c, w, b] - values[c, w, a]
                             for c, w in zip(cases, witness)), "bad difference")
        pairs[b, a] = F(score, SCALE*n), witness
    return pairs


def robust(values, cases, builds, pairs, charge):
    """Compare with the fastest single build in hindsight for each assignment."""
    worst = {}
    for b in builds:
        loss, other = max((pairs[b, a][0] + charge[b] - charge[a], a) for a in builds)
        witness = pairs[b, other][1]
        def score(t):
            cost = sum(values[c, w, t] for c, w in zip(cases, witness))
            return F(cost, SCALE*len(cases)) + charge[t]
        require(loss >= 0 and score(b)-min(map(score, builds)) == loss, "regret witness")
        worst[b] = loss, other, witness
    return worst


def sensitivity(rows, out):
    cases = sorted(inputs.grid())
    fee = fees()
    n = len(cases)
    risks, limits = [], []
    for mode in sorted({r["mode"] for r in rows}):
        t = {(r["case"], r["pct"], r["build"]): units(r["on_us"])
             for r in rows if r["mode"] == mode}
        require(len(t) == n * len(BUILDS) * len(W), mode)
        ways = counts([[(w, 0, 0) for w in W] for c in cases])
        require(sum(ways.values()) == len(W)**n, "assignment count")
        for pct in W:
            pairs = assignment(t, cases, BUILDS, pct)
            common = dict(mode=mode, pct=pct, combinations=ways[pct*n])
            for a, b in CONTRASTS:
                points = [[(w, t[c, w, a], t[c, w, b]) for w in W] for c in cases]
                mass, weights = tie([t[c, pct, a]-t[c, pct, b] for c in cases])
                row = dict(**common, baseline=a, build=b, cases=" ".join(cases),
                           move_to_tie_pct=float(100*mass) if mass is not None else None,
                           tie_weights=" ".join(map(str, weights)) if weights else "")
                for label in ("worst", "best"):
                    result = extreme(points, n*pct, label == "best")
                    for build, key in ((a, "ref"), (b, "test")):
                        require(sum(t[c, w, build] for c, w in zip(cases, result["p"])) ==
                                result[key], label)
                    row[label+"_gain"] = result["gain"]
                    row[label+"_shares"] = " ".join(map(str, result["p"]))
                limits.append(row)
            for volume in (10, 50, 100, 1000, 0):
                charge = {b: F(fee[b], volume) if volume else F(0) for b in BUILDS}
                losses = robust(t, cases, BUILDS, pairs, charge)
                best = min(z[0] for z in losses.values())
                for b, (loss, other, shares) in losses.items():
                    equal = F(sum(t[c, pct, b] for c in cases), SCALE*n) + charge[b]
                    risks.append(dict(**common, calls_million=volume or "sunk", build=b,
                        cost_us=float(charge[b]), equal_us=float(equal), regret_us=float(loss),
                        worst_vs_pg_us=float(pairs[b, "native"][0] + charge[b]),
                        chosen=int(best == loss), other=other,
                        cases=" ".join(cases), shares=" ".join(map(str, shares))))
    save(out, "sensitivity.csv", limits)
    save(out, "regret.csv", risks)
    return limits, risks
