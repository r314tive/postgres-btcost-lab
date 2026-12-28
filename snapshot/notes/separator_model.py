"""Offline conditional pricing for two ordered index paths. Run with python -B."""
from collections import defaultdict
from itertools import accumulate
from bisect import bisect_right
from statistics import median
import gzip
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "evidence"
SERIES = ("cacheflip_pivot", "tid_only", "cacheflip_anchor", "cacheflip_test", "cacheflip_hold")



def first_cut(tenant, short, J):
    """For consecutive labels 1,2,... and V+1 regular runs STRICTLY shorter than L."""
    lo, hi, reads = 1, J, 0
    candidate = None
    while lo <= hi:
        j = (lo + hi)//2
        reads += 1
        z = tenant[j] - 1 - j
        assert z in (0,1)
        if z == 1:
            candidate = j
            hi = j - 1
        else:
            lo = j + 1
    return (candidate if candidate in short else None), reads


def feasible(n,V,L,extra):
    full,rem = divmod(n-extra,V+1)
    assert (V-1)*L < n-extra and full+1 < L
    return [j for j in range(1,V) if max(0,rem-(V-j)) <= j*L-full*(j+1) <= min(j+1,rem)]


def check_small():
    from itertools import product
    count = 0
    for V in range(2, 6):
        for L in range(3, 8):
            for lengths in product(range(1, L),repeat=V+1):
                n = sum(lengths)
                if not (V-1)*L < n <= V*L:
                    continue
                ends = list(accumulate(lengths))
                short = {j for j in range(1,V) if j*L in ends}
                tenant = [bisect_right(ends,j*L)+1 for j in range(V)]
                assert len(short)<=1
                for J in range(V):
                    assert first_cut(tenant,short,J)[0] == next((j for j in short if j<=J),None)
                count += 1
    print("exhaustive small cases",count)


def rows():
    for series in SERIES:
        for path in sorted(HERE.glob(series + "-*.json.gz")):
            with gzip.open(path) as src:
                x = json.load(src)
            q = x["params"]
            n, p, k, L = q["n"], x["physical"][-1]["relpages"], q["actual"], q["L"]
            if q.get("plate") == "replay" or k not in (p - 1, p):
                continue
            assert k == p - 1 + q["extra"] and n == x["physical"][-1]["reltuples"]
            V = p - 2
            g, rem = divmod(n - q["extra"], V + 1)
            assert L/2 < g < L and (V-1)*L < n <= V*L
            groups = [g + (j < rem) for j in range(V+1)] + [1]*q["extra"]
            if q.get("swap"):
                groups[86] -= 1
                groups[117] += 1
            ends = set()
            end = 0
            for size in groups[:-1]:
                end += size
                ends.add(end)
            cuts = [j for j in range(1, V) if j*L in ends]
            S = min(cuts, default=V)
            F = max(V-1-S, 0) * L
            sorted_ends = sorted(ends)
            tenant = [bisect_right(sorted_ends, j*L)+1 for j in range(V)]
            assert set(cuts) <= set(feasible(n,V,L,q["extra"]))
            assert len(cuts)<=1
            if series == "cacheflip_pivot":
                assert tenant[1:] == [r[0] for r in x["aux"]["leaves"][1:]]
                assert groups == x["aux"]["groups"]
                assert cuts == [j for j, r in enumerate(x["aux"]["leaves"]) if j and r[1] == 0]
            rr = defaultdict(list)
            for part in x["parts"]:
                v = part["v"]
                for idx, (lb, doc) in enumerate(zip(x["labels"], part["plans"], strict=True)):
                    if series == "cacheflip_pivot":
                        if idx % 2:
                            continue
                        arm, key, rep, _ = lb
                    else:
                        if lb[0] != ("forced" if series == "tid_only" else "custom"):
                            continue
                        _, arm, key, rep = lb
                    if rep < 0:
                        continue
                    if arm == "i":
                        # S and V checked against all warmed I plans. Only btmeter measures F directly.
                        plan = doc["Plan"]
                        assert plan["Index Searches"] == S and plan["Shared Hit Blocks"] == V + S + 1
                        if v == "btmeter":
                            ctr = part["plans"][idx+1]["Plan"]
                            assert (ctr[0], ctr[5], ctr[17]) == (S, V, F)
                    rr[v, key, arm].append(doc)
            for key in range(1, 9):
                def plan(a, build="base"):
                    return rr[build, key, a][0]["Plan"]
                d = .0025 * (math.ceil(math.log2(n))+100)
                s = plan("i")["Startup Cost"]
                a = plan("a")["Total Cost"] * (1.01 if plan("a")["Startup Cost"] > 1.01*s else 1)
                price = 4*V + d*S + .0075*F + 4.0125
                values = {}
                for build in ("base", "btvisits"):
                    if (build,key,"i") not in rr:
                        continue
                    values[build] = [
                        median(round(1000*(doc["Execution Time"] + doc["Planning Time"]), 3)
                               for doc in rr[build, key, arm]) for arm in ("a", "i")]
                m = plan("ba")["Plans"][0]["Plan Rows"]
                assert m == q["sizes"][key - 1]
                yield dict(series=series, tag=path.name[len(series)+1:-8], block=q["block"],
                           V=V, S=S, F=F, k=k, n=n, tenant=tenant, key=key, L=L, m=m, a=a, price=price, values=values,
                           base=plan("i")["Total Cost"], d=d, cuts=cuts)


def loss(T, pick, b="base"):
    return sum(r["values"][b][int(pick(r))] - min(r["values"][b]) for r in T)


def opt(T, key):
    # For threshold z, choose I iff key(r)>z. Cost is constant on [z_j,z_{j+1}).
    cuts = sorted({key(r) for r in T if key(r) >= 0} | {0.})
    return min((loss(T, lambda r: key(r)>z), z, u)
               for z, u in zip(cuts, cuts[1:] + [math.inf]))


def estimate(r, use_tail=True):
    # 100 m > 425 V + 4 F at 8 KiB. At 32 KiB use 525 V.
    a = 425 if r["block"] == 8 else 525
    margin = 100*r["m"] - a*r["V"]
    if not use_tail or margin <= 0:
        return margin > 0, 0
    J = r["V"] - 1 - math.ceil(margin/(4*r["L"]))
    if J < 1:
        return True, 0
    return not any(j <= J for j in r["cuts"]), J


def mid(result):
    _, lo, hi = result
    assert math.isfinite(hi)
    return (lo+hi)/2


def report(R):
    assert len(R) == 416
    check_small()
    binary, mask_count, mask_reads = [], 0, 0
    for r in R:
        J = estimate(r)[1]
        if J:
            j, reads = first_cut(r["tenant"], r["cuts"], J)
            assert (j is None) == estimate(r)[0]
            binary.append(reads)
            js = feasible(r["n"], r["V"], r["L"], r["k"]-r["V"]-1)
            inspected = sum(j <= min(J,r["S"]) for j in js)
            mask_count += int(inspected>0)
            mask_reads += inspected
        a = 4.25 if r["block"] == 8 else 5.25
        assert estimate(r)[0] == (r["m"] > a*r["V"] + .04*r["F"])
        if r["series"] == SERIES[0] and r["key"] in (7, 8):
            print(r["tag"], r["key"], r["m"], r["a"], round(r["price"], 4),
                  r["values"], estimate(r))
    print("binary", len(binary),sum(binary),max(binary), "balanced mask",mask_count,mask_reads)
    for block in (8, 32):
        T = [r for r in R if r["block"] == block]
        X = [r for r in T if r["F"] == 0]
        Y = [r for r in T if r["F"] > 0]
        print("probes", block, sum(bool(estimate(r)[1]) for r in T))
        print("no probe optimal m/V", block, len(T), opt(T, lambda r: r["m"]/r["V"]))
        print("alpha given F=0", block, len(X), opt(X, lambda r: r["m"]/r["V"]))
        if Y:
            print("beta given F>0", block, len(Y), opt(Y, lambda r: (r["m"]-4.25*r["V"])/r["F"]))
        for U in [X, Y]:
            if U:
                print("full I only, coefficient of V", block, bool(U[0]["F"]),
                      opt(U, lambda r:(r["a"]-4.0125-r["d"]*r["S"])/r["V"]))
    for s in (*SERIES, "all", "btvisits"):
        b = "btvisits" if s == "btvisits" else "base"
        T = [r for r in R if b in r["values"] and (r["series"] == s or s in ("all", "btvisits"))]
        picks = (lambda r: r["base"] <= r["a"], lambda r: r["price"] <= r["a"],
                 lambda r: estimate(r, False)[0], lambda r: estimate(r)[0])
        probe = [r for r in T if estimate(r)[1]]
        switched = [r for r in probe if not estimate(r)[0]]
        print(s, len(T), sum(min(r["values"][b]) for r in T),
              [loss(T, f, b) for f in picks], len(probe), len(switched))
        if s == "all":
            print("gate", [(r["tag"], r["key"], estimate(r)[1], r["S"],
                            r["values"][b][1]-r["values"][b][0]) for r in switched])
            print("probe budget", sum(estimate(r)[1] for r in probe),
                  max(estimate(r)[1] for r in probe), sum(min(estimate(r)[1], r["S"]) for r in probe))

    # A matched pair differs in the existence of the short pivot, with V fixed.
    pairs = defaultdict(list)
    for r in R:
        if r["series"] in ("cacheflip_test","cacheflip_hold","cacheflip_pivot"):
            pairs[(r["series"],r["tag"][:-1],r["key"])].append(r)
    slopes = defaultdict(list)
    for (s,t,k), pair in pairs.items():
        assert len(pair)==2
        x,y = sorted(pair,key=lambda r:r["F"])
        if x["F"] == y["F"]:
            continue
        assert x["F"] == 0 and x["V"] == y["V"]
        slopes[s,t].append(1000*(y["values"]["base"][1]-x["values"]["base"][1])/y["F"])
    per_pair = [median(lst) for lst in slopes.values()]
    print("extra ns/F from paired timings",len(per_pair),min(per_pair),median(per_pair),max(per_pair))

    # A and I price inversion at identical V,S,F,K,L.
    pivot = next(r for r in R if r["tag"] == "only-b8-d1-x0-swap1" and r["key"] == 8)
    hold = next(r for r in R if r["tag"] == "hold-b8-d1-x0" and r["key"] == 4)
    assert all(pivot[k] == hold[k] for k in ("V","S","F","k","L"))
    assert pivot["a"] < hold["a"] and pivot["m"] > hold["m"]
    ta,ti = pivot["values"]["base"]
    ua,ui = hold["values"]["base"]
    a,b = ta/ti - 1,ui/ua - 1
    assert a > 0 and b > 0
    print("inverted thresholds",pivot["a"],hold["a"],"minimax",
          1+min(a,b),1+a*b/(a+b),"probability of low price",a/(a+b))
    # Omit all tables with the same leaf count and block size at once, including replays.
    cv = cv0 = 0
    for size, v in sorted({(r["block"],r["V"]) for r in R}):
        train = [r for r in R if r["block"] == size and r["V"] != v]
        test = [r for r in R if r["block"] == size and r["V"] == v]
        a0 = mid(opt(train, lambda r:r["m"]/r["V"]))
        a = mid(opt([r for r in train if not r["F"]], lambda r:r["m"]/r["V"]))
        y = [r for r in train if r["F"]]
        beta = mid(opt(y, lambda r:(r["m"]-a*r["V"])/r["F"])) if y else 0
        cv += loss(test, lambda r:r["m"] > a*r["V"] + beta*r["F"])
        cv0 += loss(test, lambda r:r["m"] > a0*r["V"])
    print("leave (block,V) out", cv, cv0)


if __name__ == "__main__":
    report(list(rows()))
