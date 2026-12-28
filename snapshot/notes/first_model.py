"""First-leaf information in a two-level skip scan. Standard library only."""
from collections import Counter
import gzip
from itertools import combinations, groupby, product
import json
from pathlib import Path
import re

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def boundaries(pages):
    return [(b[0][0], b[0][1] if a[-1][0] == b[0][0] else None)
            for a, b in zip(pages, pages[1:])]


def before(high, goal, z, seek):
    if goal is None:
        return False
    t, y = high
    return t < goal or (t == goal and
                        (y is None or y < z or (seek and y == z)))


def first_count(page, high, z):
    """Only needed when the high key is full and its ID differs from z."""
    assert high[1] is not None and high[1] != z
    goal, n = None, 0
    for t, rows in groupby([*page, high], key=lambda row: row[0]):
        ids = [row[1] for row in rows]
        n += int(ids[-1] > z) + int((goal is None or goal < t) and ids[0] <= z)
        goal = t + int(ids[-1] > z)
    return n


def predict(pivots, first_page, z, sizes):
    """No other page contents are inspected. None denotes abstention."""
    assert len(sizes) == len(pivots)+1 and min(sizes) >= 2
    mode, g = "seek", None
    forced = []
    S = V = 0
    for j, (u, y) in enumerate(pivots):
        seek = mode == "seek"
        left = before((u, y), g, z, seek)
        if seek and left:
            continue
        V += 1
        if mode == "check" and left:
            mode = "seek"
            continue
        S += seek
        if not seek:
            forced.append(j)
        h = u + int(y is not None and y > z)
        if y == z:
            mode = "open"
        elif not seek or y is None:
            mode = "check"
        elif j == 0:
            mode = "check" if first_count(first_page, (u, y), z) > 3 else "seek"
        elif h-g <= 3:
            mode = "seek"
        else:
            return None
        g = h
    return sum(sizes[j] for j in forced), S + int(mode == "seek"), V+1


def replay(pages, z):
    """Tuple-based reference for this model, independent of the run count."""
    mode, g = "seek", None
    F = S = V = 0
    for page, high in zip(pages, boundaries(pages)):
        first = mode == "seek"
        if first and before(high, g, z, True):
            continue
        V += 1
        if mode == "check" and before(high, g, z, False):
            mode = "seek"
            continue
        S += first
        forced = not first and len(page) >= 2
        if forced:
            # All data entries use startikey=1. Reset before high key.
            F += len(page)
            g = None
        count = 0
        for i in range(len(page) if forced else 0, len(page)+1):
            at_high = i == len(page)
            t, y = high if at_high else page[i]
            if g is not None and (t < g or (t == g and (y is None or y <= z))):
                if at_high:
                    mode = "open"
                continue
            count += 1
            g = t + int(y is not None and y > z)
            if y == z:
                if at_high:
                    mode = "open"
                continue
            if high == (g, None):
                mode = "check"
                break
            if at_high or before(high, g, z, False):
                mode = "seek" if first and count <= 3 else "check"
                break
    return F, S + int(mode == "seek"), V+1


def slice_pages(flat, sizes):
    pages, i = [], 0
    for n in sizes:
        pages.append(list(flat[i:i+n]))
        i += n
    assert i == len(flat)
    return pages


def small():
    n = 0
    for sizes in ((2, 2, 2), (3, 2, 2), (4, 3, 2), (2, 2, 3, 2)):
        for keys in combinations(product(range(1, 5), range(1, 4)), sum(sizes)):
            p = slice_pages(keys, sizes)
            b = boundaries(p)
            if any(y[0]-x[0] > 2 for x, y in zip(b, b[1:])):
                continue
            for z in range(5):
                assert replay(p, z) == predict(b, p[0], z, sizes), (p, z)
                n += 1
    print("small queries", n)


def shared_example(gap3, dense, L=261, M=53):
    # z=10. Swap only the tenants assigned to two IDs.
    a, b = (20, 1) if dense else (1, 20)
    if gap3:
        first = [(1, 10)] + [(1, 3000+i) for i in range(L-2)] + [(2, 2)]
        second = [(2, 3)] + [(2, 6000+i) for i in range(L-5)]
        second += [(3, a), (4, b), (4, 30), (5, 40)]
        pages = [first, second]
    else:
        first = [(1, 10)] + [(1, 3000+i) for i in range(L-4)]
        first += [(2, a), (3, b), (3, 30)]
        pages = [first]
    while len(pages) < M:
        t = pages[-1][-1][0]
        j = len(pages)
        pages.append([(t + int(i == L-1), 10000+j*L+i) for i in range(L)])
    flat = [x for page in pages for x in page]
    assert flat == sorted(flat) and len({y for t, y in flat}) == M*L
    return pages


def shared_test():
    for gap in (False, True):
        pair = [shared_example(gap, dense) for dense in (False, True)]
        lo, hi = pair
        assert boundaries(lo) == boundaries(hi)
        assert [Counter(t for t, _ in p) for p in lo] == [Counter(t for t, _ in p) for p in hi]
        assert [sorted(y for _, y in p) for p in lo] == [sorted(y for _, y in p) for p in hi]
        assert (lo[0] == hi[0]) == gap
        for i, pages in enumerate(pair):
            b = boundaries(pages)
            s = predict(b, pages[0], 10, list(map(len, pages)))
            value = replay(pages, 10)
            assert value[0] == (51-int(gap))*261*i
            assert (s is None if gap else value == s)
            print("gap three" if gap else "first", i, value, s)


def mass_pair(bits, L, kept=2):
    """T,U swap interior rows but preserve global IDs, positions and correlation."""
    pages = [[(1, i+1) for i in range(L)]]
    physical = pages[0].copy()
    for block, dense in enumerate(bits):
        t = 2+3*block
        base = (1+5*block)*L
        v = [(t+2, base+4*L+j+1) for j in range(L)]
        endpoints, x, y = [], [], []
        for j in range(2*L):
            for bit in (0, 1):
                key = base+2*j+bit+1
                if j % L == 0 or (kept == 2 and j % L == L-1):
                    endpoints.append((t+bit, key))
                elif not bit:
                    xgroup = t if dense else t+1
                    (x if j < L else y).append((xgroup if j < L else 2*t+1-xgroup, key))
        h = L-kept
        def left(d):
            if h % 2 == 0:
                return d % 2 == 0
            return d in (-3, 1, 2) or (abs(d)>=4 and d % 2 == 0)
        xy = [v[0] if d == 0 else x.pop() if left(d) else y.pop()
              for d in range(-h, h+1)]
        assert not x and not y
        chunk = endpoints + xy + v[1:]
        physical += chunk
        sizes = [L, kept, kept, L, L] if dense else [kept, L, L, kept, L]
        pages.extend(slice_pages(sorted(chunk), sizes))
    rho_term = sum(i*j for i, j in enumerate(sorted(range(len(physical)), key=lambda j: physical[j][0])))
    return pages, rho_term, [y for _, y in physical]


def mass_test():
    for L, m in ((261, 20), (1051, 20)):
        lo, r0, ids0 = mass_pair([0]*m, L)
        hi, r1, ids1 = mass_pair([1]*m, L)
        assert r0 == r1 and ids0 == ids1 and len(ids0) == len(set(ids0))
        assert lo[0] == hi[0] and boundaries(lo) == boundaries(hi)
        assert [(p[0], p[-1]) for p in lo] == [(p[0], p[-1]) for p in hi]
        assert Counter(t for p in lo for t, _ in p) == Counter(t for p in hi for t, _ in p)
        for pages in (lo, hi):
            y = predict(boundaries(pages), pages[0], 1, list(map(len, pages)))
            assert y == replay(pages, 1) == (m*(2 if pages is lo else L), 1+2*m, 1+4*m)
            print("occupancy", L, m, len(ids0), y)


def singleton():
    L, m = 1051, 20
    a, r, ids = mass_pair([0]*m, L, 1)
    b, s, other = mass_pair([1]*m, L, 1)
    assert a[0] == b[0] and boundaries(a) == boundaries(b) and r == s and ids == other
    assert Counter(t for p in a for t, _ in p) == Counter(t for p in b for t, _ in p)
    assert replay(a, 1) == (0, 1+2*m, 1+4*m)
    assert replay(b, 1) == (L*m, 1+2*m, 1+4*m)
    print("singletons (outside predict precondition)", replay(a, 1), replay(b, 1))


def independent():
    L, m = 9, 6
    constant = None
    for bits in product((0, 1), repeat=m):
        pages, rho, ids = mass_pair(bits, L)
        key = (pages[0], boundaries(pages), ids, rho)
        if constant is None:
            constant = key
        assert key == constant
        val = replay(pages, 1)
        assert val == predict(key[1], key[0], 1, list(map(len,pages)))
        assert val == (2*m+(L-2)*sum(bits), 1+2*m, 1+4*m)
    print("mixed independent blocks", 2**m)
    L, m = 1051, 20
    for k in (0, 1, 16, 20):
        gap = (m-k)*(L-2)
        print("read blocks, minimax absolute and multiplicative", k, gap/2, (1+gap/(2*m))**0.5)


def archived():
    cnt = Counter()
    for path in sorted(EVIDENCE.glob("phase_hidden-*.json.gz")):
        data = json.loads(gzip.decompress(path.read_bytes()))
        q = data["params"]
        L, early = q["L"], q["layout"] == "early"
        p0 = [(1 + (8*i//(L-1) if early else 8*int(i == L-1)),
               3100000019+43*(i+1)) for i in range(L)]
        leaves = data["aux"]["leaves"]
        piv = [(t, z or None) for t,z,*_ in leaves[1:]]
        sizes = [v[4] for v in leaves]
        part, = [p for p in data["parts"] if p["v"] == "btmeter"]
        for (arm,k,i,meter), doc in zip(data["labels"], part["plans"], strict=True):
            if arm != "i" or i < 0:
                continue
            if not meter:
                plan = doc["Plan"]
                z = int(re.findall(r"\d{10,}", plan["Index Cond"])[0])
                assert z == 3100000019+43*k
                continue
            fields = doc["Plan"]
            value = predict(piv, p0, z, sizes)
            assert value == (fields[17], plan["Index Searches"], fields[5])
            cnt[first_count(p0, piv[0], z)] += 1
    assert cnt == {10: 96, 3: 96}
    print("phase_hidden measured repetitions by first count", dict(cnt))


if __name__ == "__main__":
    small()
    shared_test()
    mass_test()
    independent()
    singleton()
    archived()
