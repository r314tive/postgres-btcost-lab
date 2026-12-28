"""Bounds from separators of a one-level B-tree. Stdlib only, no server."""
from collections import Counter, defaultdict
from itertools import combinations_with_replacement, product
from pathlib import Path
from statistics import median
import gzip
import json
import math


def split(rows, sizes):
    assert len(rows) == sum(sizes)
    pages = []
    i = 0
    for n in sizes:
        pages.append(rows[i:i + n])
        i += n
    return pages


def separators(pages, full):
    return tuple((r[0][0], r[0][1] if full and l[-1][0] == r[0][0] else None)
                 for l, r in zip(pages, pages[1:]))


def limits(sizes, piv, full, a, z):
    """Assume a realizable observation, IDs can increase with global rank."""
    t = [p[0] for p in piv]
    b = [int(p[1] is not None) for p in piv]
    yield (1 - b[0] if full else 0, min(sizes[0] - b[0], t[0] - a))
    for j in range(1, len(t)):
        gap = t[j] - t[j - 1]
        yield (0, min(sizes[j] - 1 - b[j], gap - 1) if gap else 0)
    yield (0, min(sizes[-1] - 1, z - t[-1]))


def exhaustive():
    seqs = obs = 0
    for length in (2, 3, 4):
        for sizes in product(range(1, 4), repeat=length):
            box = defaultdict(set)
            for ts in combinations_with_replacement(range(1, 6), sum(sizes)):
                seqs += 1
                pages = split([(t, 2 * r) for r, t in enumerate(ts, 1)], sizes)
                seen = {p[0][0] for p in pages[1:]}
                h = tuple(len({t for t, _ in p} - seen) for p in pages)
                assert len(seen) + sum(h) == len(set(ts))
                for full in (False, True):
                    box[full, separators(pages, full)].add(h)
            for (full, piv), possible in box.items():
                bounds = limits(sizes, piv, full, 1, 5)
                assert possible == set(product(*(range(l, u + 1) for l, u in bounds)))
            obs += len(box)
    print("exhaustive sequences, observations", seqs, obs)


def toy():
    # Middle leaf. Fixed first tuple, fixed last tenant, suffix target 3.
    positive = []
    for mid in combinations_with_replacement(range(1, 8), 5):
        rows = list(zip((1, *mid, 7), range(10, 24, 2)))
        for j in range(1, 7):
            alt = rows[:]
            alt[j] = (alt[j][0], 3)
            if alt == sorted(alt):
                positive.append(alt)
    costs = []
    for ts in [(1,) * 6 + (7,), tuple(range(1, 8))]:
        orig = list(zip(ts, range(10, 24, 2)))
        diffs = {sum(1 << i for i in range(7) if orig[i] != r[i]) for r in positive}
        costs.append(min(mask.bit_count() for mask in range(128)
                         if all(mask & d for d in diffs)))
    assert costs == [2, 6]
    print("positive completions, minimum probes", len(positive), costs)


def certificate(pages, target, upper=12850):
    """Minimum tuple probes. ID may recur on other tenants.
    Precondition for this formula: first leaf is known to have tenant 1;
    its target is present or bracketed. All other leaves have IDs > target.
    """
    piv = separators(pages, True)
    p = pages[0]
    assert piv[0][0] == 1 and p[-1][0] == 1
    j = next(i for i, row in enumerate(p) if row[1] >= target)
    if p[j][1] == target:
        assert j == 0 or p[j-1][1] < target - 1
        total = 1  # May replace the target by target - 1.
    else:
        assert 0 < j and p[j-1][1] < target < p[j][1]
        total = 2  # May replace either neighbor by target.
    for j, p in enumerate(pages[1:], 1):
        assert all(i > target for _, i in p)
        known = piv[j-1][1] is not None
        ceiling = (upper if j == len(piv) else
                   piv[j][0] - int(piv[j][1] is None))
        assert p[-1][0] <= ceiling
        # Probe each run start (unless revealed) and the preceding
        # tuple of each within-page change (unless already known).
        changes = {}
        for i, (a, _) in enumerate(p):
            if i == 0 or a != p[i-1][0]:
                if i or not known:
                    changes[i] = a
                if i > 0 and not (i == 1 and known):
                    changes.setdefault(i-1, a)
        if p[-1][0] < ceiling:
            changes.setdefault(len(p)-1, ceiling)
        for i, a in changes.items():
            alt = (a, target)
            assert not i or p[i-1] < alt
            assert i == len(p)-1 or alt < p[i+1]
            assert i or (not known and a == piv[j-1][0])
            assert i < len(p)-1 or j == len(piv) or (
                a < piv[j][0] if piv[j][1] is None else a == piv[j][0] and alt < piv[j])
        total += len(changes)
    return total


def synthetic():
    b = 32768
    q = (b - 48 - b // 10) // 28
    sizes = [q] * 48 + [51400 - 48 * q]
    assert q == 1051 and sizes[-1] == 952
    v = [1] + [144 + (12850 - 144) * j // 19 for j in range(20)]
    t = [v[j * 21 // 48] for j in range(48)]
    worlds = []
    for dense in (False, True):
        labels = [1] * q
        for l, u in zip(t, t[1:]):
            middle = [n for n in range(l + 1, u)
                      for _ in range(4 if l == 1 else int(dense))]
            assert len(middle) <= q - 2
            labels += [l] * (q - 1 - len(middle)) + middle + [u]
        labels += [t[-1]] * sizes[-1]
        assert labels == sorted(labels)
        worlds.append(split([(a, 2 * r) for r, a in enumerate(labels, 1)], sizes))
    sparse, dense = worlds
    piv = separators(sparse, True)
    assert piv == separators(dense, True) and all(j is not None for _, j in piv)
    common = Counter(x[0] for l, r in zip(sparse, dense) for x, y in zip(l, r) if x == y)
    assert len(common) == 163 and min(common.values()) >= 4
    ds = [len({a for p in w for a, _ in p}) for w in worlds]
    g = len(set(t))
    bounds = list(limits(sizes, piv, True, 1, 12850))
    assert [g + sum(col) for col in zip(*bounds)] == [21, 12850]
    assert ds == [163, 12850]
    count = Counter(a for p in dense for a, _ in p)
    hidden = set(count) - set(common)
    assert all(count[x] == 1 for x in hidden)
    for p in dense:
        for i, (a, _) in enumerate(p):
            if a in hidden:
                assert 0 < i < q - 1 and p[i-1] < (a, 3) < p[i+1]
    for hit, expected in [(False, [326, 13013]), (True, [325, 13012])]:
        if hit:
            for w in worlds:
                w[0][0] = (1, 3)
        costs = [certificate(w, 3) for w in worlds]
        assert costs == expected
        ratio = costs[1] / costs[0]
        print("synthetic m, g, D, hit, certificate, ratio, minimax floor",
              len(piv), g, ds, hit, costs, ratio, math.sqrt(ratio))
    weights = sorted((u - l - 1 for l, u in zip(v[1:], v[2:])), reverse=True)
    assert sum(weights) == len(hidden)
    for k in (0, 1, 4, 8, 16, 19):
        residual = sum(weights[k:])
        print("leaves, unobserved, factors D and C", k, residual,
              math.sqrt(1 + residual / 163), math.sqrt(1 + residual / 325))
    n = len(hidden)
    assert n == 12687
    print("permutation worst, uniform mean", n - 1, (n + 1) / 2 - 1 / n)


def reconstruct(x, root):
    # Generate the ordinal first, then apply the original SQL transform.
    par = x["params"]
    n, k = par["n"], par["k"]
    assert (n, k, par["initial"], par["layout"]) == (51400, 163, 652, "mixed")
    starts = {}
    i = 1
    for s, m in enumerate(par["sizes"], 1):
        starts[i] = s
        i += m
    starts[i] = 900
    rows = [(1 + (i-1) % k, 1000+i) for i in range(1, 4*k+1)]
    j = 0
    for i in range(1, n - 4*k + 1):
        if i in starts:
            rows.append((1, starts[i]))
        else:
            t = 1 + j % (n//4) if i <= 2*n//5 else 1
            rows.append((t, 100000+i))
            j += 1
    rows = [(a, 3100000019 + 43 * i) for a, i in rows]
    q = 1051
    dense = split(sorted(rows), [q] * 48 + [n - 48*q])
    scan = root / "density_scan-fresh-b32-k163-w120-mixed.json.gz"
    assert signature(dense) == json.loads(gzip.decompress(scan.read_bytes()))["aux"]["leaves"]
    piv = separators(dense, True)
    visible = {p[0] for p in piv}
    fixed = visible | set(range(1, k+1))
    sparse = []
    for p in dense:
        anchor = min((a for a, _ in p if a not in fixed), default=None)
        sparse.append(sorted((a if a in fixed else anchor, i) for a, i in p))
    assert separators(sparse, True) == piv
    ds = []
    for w in (sparse, dense):
        flat = [row for p in w for row in p]
        assert flat == sorted(flat)
        assert sorted(i for _, i in flat) == sorted(i for _, i in rows)
        assert all(w[0][j-1] == (1, 3100000019 + 43 * j) for j in range(1, 9))
        assert all(i > 3100000019 + 43 * 8 for _, i in flat[8:])
        ds.append(len(set(a for a, _ in flat)))
    assert (len(piv), len(visible), len(fixed), ds) == (48, 21, 182, [202, 12850])
    for key in (2, 8):
        costs = [certificate(w, 3100000019 + 43 * key) for w in (sparse, dense)]
        assert costs == [391, 20535]
        print("modeled mixed", key, len(piv), len(visible), len(fixed), ds, costs,
              math.sqrt(costs[1] / costs[0]))


def signature(pages):
    piv = [(0, 0), *separators(pages, True)]
    return [[t, i or 0, p[0][0], p[-1][0], len(p), len({a for a, _ in p})]
            for (t, i), p in zip(piv, pages)]


def twins(root):
    paths = sorted(root.glob("density_twins-*.json.gz"))
    assert len(paths) == 12
    shapes = {}
    checks = defaultdict(list)
    for path in paths:
        x = json.loads(gzip.decompress(path.read_bytes()))
        par = x["params"]
        q, h, m, tag = (par[a] for a in ("L", "h", "m", "layout"))
        labels = [1] * (q*h)
        for j in range(m):
            for r in range(q):
                delta = 8 if r == q-1 else 0
                if tag == "packed":
                    delta = max(0, r - q + 9)
                elif tag == "all" or j == {"early": 0, "middle": m//2, "late": m-1}.get(tag):
                    delta = 8*r // (q-1)
                labels.append(1+8*j+delta)
        pages = split([(a, 3100000019+43*i) for i, a in enumerate(labels, 1)], [q]*(h+m))
        assert signature(pages) == x["aux"]["leaves"]
        piv = separators(pages, True)
        assert shapes.setdefault(q, piv) == piv
        c = certificate(pages, 3100000019+43*2, 1+8*m)
        assert c == 1 + {"all": 16*m, "packed": 9*m, "none": 2*m}.get(tag, 2*m+14)
        p = next(p for p in x["parts"] if p["v"] == "btmeter")
        counters = [tuple(d["Plan"]) for (arm,k,i,meter),d in zip(x["labels"],p["plans"])
                    if arm == "i" and k == 2 and meter and i >= 0]
        assert len(counters) == 5 and len(set(counters)) == 1
        check = counters.pop()[6]
        if tag in ("early", "middle", "late"):
            checks[q, len(set(labels)), c].append(check)
        print("twins L, layout, D, C, check", q, tag, len(set(labels)), c, check)
    assert len(checks) == 2
    for key, counts in checks.items():
        assert len(counts) == 3
        print("twins L, D, C, optimal factor", key, math.sqrt(max(counts) / min(counts)))


def measured():
    archive = Path(__file__).resolve().parents[1] / "evidence" / (
        "quota_result-fresh-b32-k163-w120-mixed.json.gz")
    with gzip.open(archive, "rt", encoding="utf-8") as f:
        x = json.load(f)
    reconstruct(x, archive.parent)
    twins(archive.parent)
    assert x["aux"] == {"shape": "48 21", "actual": 12850}
    assert x["params"]["n"] == 51400
    for p in x["parts"]:
        for case in (2, 8):
            docs = [d for (arm, k, i), d in zip(x["labels"], p["plans"], strict=True)
                    if arm == "native" and k == case and i >= 0]
            assert len(docs) == 3
            print("recorded", p["v"], case, "B, us, searches",
                  median(sum(d["Plan"]["Shared " + key + " Blocks"]
                             for key in ("Hit", "Read")) for d in docs),
                  median(round(1000 * d["Execution Time"]) for d in docs),
                  [d["Plan"].get("Index Searches") for d in docs])


if __name__ == "__main__":
    exhaustive()
    toy()
    synthetic()
    measured()
