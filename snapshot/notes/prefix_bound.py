"""Read the fixed t000593..t002487 slice only. No imports from the test harness."""
from collections import Counter
import gzip
import json
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack

ROOT = Path(__file__).resolve().parents[1]
PATCH = "56c70ba0f8e24743a189c47f7f9ab36afda309994cdc2744466624788b190e5a"
DEST = {"prefix": "t_by_id", "full": "t_u", "any1": "t_u"}


def ceildiv(x, y):
    return (x + y - 1) // y


def synthesized_slot(n, k, n0):
    """Only for verifying the generator on a complete, sorted ANALYZE sample."""
    q, rem = divmod(n, k)
    left = n0
    before = []
    for value in range(k):
        count = q + int(0 < value <= rem)
        before.append(min(left, count))
        left -= before[-1]
        if not left:
            break
    assert min(before) >= 2 and len(before) <= 100 and n0 <= 30000
    freq = [unpack("f", pack("f", m / n0))[0] for m in before]
    assert [round(f * n0) for f in freq] == before
    return before, freq


def buffers(doc):
    return sum(doc["Plan"][source + " " + what + " Blocks"]
               for source in ("Shared", "Local") for what in ("Hit", "Read"))


def fixed():
    assert sha256((ROOT / "project.patch").read_bytes()).hexdigest() == PATCH
    for num in range(593, 2488):
        tag = f"t{num:06d}"
        s = json.loads((ROOT / "summaries" / (tag + ".json")).read_bytes())
        if s["params"]["family"] != "wide":
            continue
        with gzip.open(ROOT / "records" / (tag + ".json.gz")) as src:
            x = json.load(src)
        q = x["params"]
        assert s["id"] == tag and s["focus"] == "project" and q == s["params"]
        assert x["patches"]["project"] == s["patches"]["project"] == PATCH
        b = x["block"] * 1024
        phys = {r["relname"]: r for r in x["physical"]}
        heap = phys["t"]
        h0, n0 = heap["relpages"], heap["reltuples"]
        h = heap["bytes"] // b
        n = round(n0 / h0 * h)
        a = next(v for v in x["stats"] if v["attname"] == "a")
        d, w = a["n_distinct"], a["avg_width"]
        ratios = {key: n * w / phys[key]["bytes"] for key in ("t_a", "t_x") if key in phys}
        plans = x["plans"]["project"]
        scores = {name: s["scores"][name]["project"] for name in DEST}
        for name, result in scores.items():
            assert result["valid"] and result["b"] == buffers(plans[name])
            for ix, count in result["forced"].items():
                assert count == buffers(plans[name + "_force_" + ix])
        p = scores["prefix"]
        by_id = plans["prefix_force_t_by_id"]["Plan"]
        assert by_id["Index Searches"] in (2, 3)
        assert p["forced"]["t_by_id"] == 2 * by_id["Index Searches"] + 1
        narrow = (h > h0 and d > 1 and a["correlation"] == 1
                  and q["mode"] == "custom" and round(max(ratios.values())) > 1)
        # Same gate using the old indexes alone. Check U, X and A separately.
        for ix in ("t_u","t_x","t_a"):
            if ix not in phys:
                continue
            index_growth = phys[ix]["relpages"] < phys[ix]["bytes"] // b
            alt = (index_growth and d > 1 and a["correlation"] == 1
                   and q["mode"] == "custom" and round(max(ratios.values())) > 1)
            assert alt == narrow
        row = dict(tag=tag, scores=scores, gate=narrow, missing=False, kind=s["kind"],
                   candidate=False, forced_time=None,
                   config=tuple(sorted((k, v) for k, v in q.items() if k != "seed")) + (b,))
        if narrow:
            # From here onwards use the input generator solely to verify the hypothesis.
            assert q["layout"] == "sorted" and q["stats"] == "stale"
            old_indexes = [phys[i] for i in ("t_u","t_x","t_a") if i in phys]
            assert all(i["reltuples"] == n0 < n for i in old_indexes)
            assert all(i["relpages"] < i["bytes"]//b for i in old_indexes)
            N, k = q["n"], q["distinct"]
            assert N // 4 == n0 and w == q["width"] + 4 <= 1024
            old, freq = synthesized_slot(N, k, n0)
            assert len(old) == d
            value = min(12345, N) % k
            u = plans["prefix_force_t_u"]["Plan"]
            assert (u.get("Index Cond") or u["Recheck Cond"]).startswith("(a = 'A" + str(value).zfill(len(str(k-1))))
            m = N // k + int(0 < value <= N % k)
            assert m == 1 + u["Rows Removed by Filter"]
            miss = value >= d
            # Reconstruct the residual for a constant outside the modeled full MCV.
            est = max(0., 1-sum(freq)) if miss else freq[value]
            candidate = round(n * est) <= 1
            assert candidate == miss and miss == (p["path"] != "t_by_id")
            assert round(min(ratios.values())) > 1  # X can rely on its own size
            M = round(n0 * max(freq))
            if miss:
                assert d >= 3 and M == ceildiv(N, k) and m in (M-1, M) and n0 // d <= m <= n0 // (d - 1)
                # Fixed-width lower bound. Omit alignment, allowing even more tuples.
                capacity = (b - 24) // (4 + 24 + 8 + 4 + w + 678 + 676)
                assert capacity == (3 if b == 8192 else 13)
                lower = 1 + ceildiv(ceildiv(n0, d) - 1, capacity)
                assert lower > 7 and p["best"] == p["forced"]["t_by_id"]
                assert all(B >= lower for path, B in p["forced"].items() if path != "t_by_id")
                def forced_time(path):
                    doc = plans["prefix_force_" + path]
                    return round(1000 * (doc["Execution Time"] + doc["Planning Time"]))
                row.update(candidate=candidate, missing=miss, lower=lower, M=M, m=m,
                           first=min(old), n0=n0, d=d, n=n, value=value,
                           ratio=min(ratios.values()), uc=u["Total Cost"], ic=by_id["Total Cost"],
                           forced_time=(forced_time(p["path"]), forced_time("t_by_id")),
                           k=k, N=N, heap=capacity)
        yield row



def check_bounds():
    """Exhaust all nontrivial cuts in short sorted modulo sequences."""
    nchecks = 0
    for N in range(3, 51):
        for k in range(3, N+1):
            t, rem = divmod(N, k)
            lengths = [t + int(0 < j <= rem) for j in range(k)]
            assert sum(lengths) == N
            for n0 in range(lengths[0]+1, N):
                seen = []
                left = n0
                for length in lengths:
                    seen.append(min(left, length))
                    left -= seen[-1]
                    if not left:
                        break
                d, M = len(seen), max(seen)
                for m in lengths[d:]:
                    assert n0 // d <= m <= n0 // (d - 1)
                    assert M - 1 <= m <= M + 1
                    if d >= 3:
                        assert M == ceildiv(N, k) and m in (M-1, M)
                    nchecks += 1
    print("checked short sequences / cuts / unknowns", nchecks)


def check_twins():
    """Verify equal key order and equality pattern under a monotone relabeling."""
    def world(label):
        def row(j, v):
            return (42 if j in (0, 1000) else 10000+j, 1, v, j%97, j)
        data = [row(i, label[0]) for i in range(1000)] + [row(1000, label[1])]
        hits = [r for r in data if r[2] == "Q"]
        assert sum(r[0] == 42 for r in hits) == 1
        ranks = []
        for cols in ((2, 3, 4), (1, 2), (2,), (1, 0)):
            keys = [tuple(r[i] for i in cols) for r in data]
            number = {v: i for i,v in enumerate(sorted(set(keys)))}
            ranks.append([number[key] for key in keys])
        return len(hits), ranks
    left, right = world("PQ"), world("QR")
    assert left[1] == right[1] and (left[0], right[0]) == (1, 1000)


def bound(rows):
    assert len(rows) == 1027
    changed = [r for r in rows if r["candidate"]]
    print("slice", len(rows), "gated", sum(r["gate"] for r in rows), "absent", len(changed))
    print("changes", Counter(r["kind"] for r in changed),
          Counter(r["scores"]["prefix"]["path"] for r in changed))
    print("configurations excluding seed", len({r["config"] for r in changed}))
    print("size pairs", Counter((r["N"], r["k"]) for r in changed))
    print("M minus m", Counter(r["M"]-r["m"] for r in changed))
    print("lowest heap+index", min((r["lower"], r["tag"]) for r in changed))
    print("minimum old group", min(r["first"] for r in changed),
          "max error", max(abs(r["m"]-r["M"]) for r in changed),
          "min size ratio", min(r["ratio"] for r in changed))
    print("prefix forced us", [sum(r["forced_time"][i] for r in changed) for i in [0,1]],
          "wins", sum(r["forced_time"][0] > r["forced_time"][1] for r in changed))
    for tag in ("t001744", "t002439", "t001172"):
        r = next(r for r in changed if r["tag"] == tag)
        print(tag, {k: v for k,v in r.items() if k not in ("scores","config")},
              r["scores"]["prefix"]["forced"])
    for name, dest in DEST.items():
        def score(r):
            return r["scores"][name]
        def current(r):
            return score(r)["b"]
        def revised(r):
            return score(r)["forced"][dest] if r["candidate"] else current(r)
        assert all(revised(r) <= current(r) for r in rows)
        print(name, "best", sum(score(r)["best"] for r in rows))
        for cost in (current, revised):
            ratio = lambda r: cost(r) / score(r)["best"]
            print(cost.__name__, sum(cost(r) for r in rows), max((ratio(r), r["tag"]) for r in rows),
                  "over 10x", sum(ratio(r)>10 for r in rows),
                  "improved",sum(cost(r)<current(r) for r in rows))


if __name__ == "__main__":
    check_bounds()
    check_twins()
    bound(list(fixed()))
