"""Regular (tenant,id) B-tree. Independent archival replay, no database access.
predict returns F/L, searches, leaf visits. No observed counter enters it.
"""
from collections import Counter, defaultdict
from math import gcd
from pathlib import Path
import gzip
import json
import re
import sys

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
SERIES = ("jointleaf_phase", "jointleaf_period", "jointleaf_rank", "jointleaf_jump")
ID0 = 3100000019


def last_leaf(K, G, L):
    # The bulk loader splits on receipt of another tuple after L+1.
    return max(0, (K*G-2)//L)


def predict(K, G, L, r, trace=None):
    """0-based tenant and leaf. g=-1 is the initial skip-array sentinel."""
    assert K >= 1 and L >= 2 and G >= 2 and 0 <= r < G
    Q = last_leaf(K, G, L)
    j, g, mode = 0, -1, "seek"
    f = searches = visits = 0
    while True:
        visits += 1
        searches += int(mode == "seek")
        if trace is not None:
            trace.append((j, g, mode, f))
        if j == Q:
            return f, searches, visits
        u, v = divmod((j+1)*L, G)
        # Compare high key with the query's second attribute. At v=0
        # it has been truncated, which has a separate recheck rule.
        z = v*K + u - r*K
        if mode == "check" and (u < g or (u == g and (v == 0 or z < 0))):
            h, next_mode = g, "seek"
        else:
            f += int(mode != "seek")
            h = u + int(v > 0 and z > 0)
            if v > 0 and z == 0:
                next_mode = "open"
            elif mode == "seek" and v > 0 and h-g <= 3:
                next_mode = "seek"
            else:
                next_mode = "check"
        if next_mode == "seek":
            # With h>0 and r>0 a full pivot at hG+r is greater than
            # (h, target). The descent therefore lands on the previous leaf.
            new = min(Q, (h*G + r - int(h > 0 and r > 0)) // L)
        else:
            new = j + 1
        assert j < new <= Q
        j, g, mode = new, h, next_mode


def closed(K, G, L, r):
    """Constant number of arithmetic operations after gcd, G >= L."""
    assert K >= 1 and G >= L >= 2 and 0 <= r < G
    Q = last_leaf(K, G, L)
    delta = G - L
    interior = max(0, Q - 1)
    if not delta:
        return interior
    if delta > L:
        return int(r == L and interior > 0)
    head = min(interior, 1 + L//delta) if r == L else 0
    if not delta < r <= L:
        return head
    period = G//gcd(G, L)
    count = interior//period
    if count == 0:
        return head
    length = 1 + (L-r)//delta
    tail = (count-1)*length + min(length, Q-count*period)
    return head + tail - int(head >= period)


def expected_leaves(K, G, L):
    Q = last_leaf(K, G, L)
    for j in range(Q+1):
        a = j*L
        b = K*G if j == Q else a + L
        u, v = divmod(a, G)
        pivot_id = ID0 + 43*(1 + K*v + u) if v else 0
        end = (b-1)//G
        yield [u+1 if j else 0, pivot_id, u+1, end+1, b-a, end-u+1]


def old_prediction(kind, K, G, L, r):
    step = G-L
    if kind == "jointleaf_phase" or r in (0, 1, L, L+1):
        return min(K-1, 1+L//step) if r == L else 0
    assert kind == "jointleaf_period"
    return min(max(0, (K*G-1)//L - (L//step+1)), 1+(L-r)//step)


def replay(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)
    q = data["params"]
    K, G, L = q["k"], q["per"], q["L"]
    assert K*G == q["n"] and K == data["aux"]["actual"]
    assert list(expected_leaves(K, G, L)) == data["aux"]["leaves"]
    met, = [p for p in data["parts"] if p["v"] == "btmeter"]
    by_key = defaultdict(dict)
    for (arm, key, rep, meter), doc in zip(data["labels"], met["plans"], strict=True):
        if arm == "i" and rep >= 0:
            by_key[key, rep][meter] = doc["Plan"]
    for k, nominal in enumerate(q["ranks"], 1):
        rows = set()
        for rep in range(q["reps"]):
            pair = by_key[k, rep]
            plan, m = pair[0], pair[1]
            assert plan["Index Name"] == "t_by_id" and plan["Actual Rows"] == 1
            arg, = re.findall(r"\d{10,}", plan["Index Cond"])
            r, rem = divmod(int(arg)-ID0-43, 43*K)
            assert rem == 0 and 0 <= r < G and len(m) == 18 and m[17] % L == 0
            rows.add((r, m[17]//L, plan["Index Searches"], m[5],
                      plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]))
        (r, f, s, p, b), = rows
        yield q["tag"], K, G, L, k, nominal, r, (f, s, p, b)


def check(kind):
    totals = Counter()
    seen = set()
    for path in sorted(EVIDENCE.glob(kind+"-*.json.gz")):
        for tag, K, G, L, k, nominal, r, measured in replay(path):
            label = (tag, k, nominal, r)
            totals["points"] += 1
            totals["mislabeled"] += int(nominal != r)
            seen.add((tag, r))
            if nominal != r:
                print("argument", label)
            if kind in SERIES[:2]:
                old = old_prediction(kind, K, G, L, nominal)
                totals["old"] += int(old == measured[0])
                totals["old_actual"] += int(old_prediction(kind, K, G, L, r) == measured[0])
                if old != measured[0]:
                    print("old miss", label, old, measured[0])
            totals["nominal_F"] += int(predict(K, G, L, nominal)[0] == measured[0])
            f, s, p = predict(K, G, L, r)
            if G >= L:
                assert closed(K, G, L, r) == f
                totals["closed"] += 1
            expected = (f, s, p, 1+s+p)
            totals["F"] += int(f == measured[0])
            totals["FSP"] += int(expected[:3] == measured[:3])
            totals["FSPB"] += int(expected == measured)
            if expected != measured:
                print("residual", label, expected, measured)
    assert totals["points"] > 0
    print(kind, len(seen), "unique (table,rank)", dict(totals))
    return totals


def exhaustive():
    checked = 0
    for L in range(2, 19):
        for G in range(L, 3*L+1):
            for K in range(1, 21):
                for r in range(G):
                    assert predict(K, G, L, r)[0] == closed(K, G, L, r), (K,G,L,r)
                    checked += 1
    print("synthetic equivalence checks", checked)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        assert sys.argv[1:] == ["--hold"]
        check("phase_hold")
    else:
        results = [check(group) for group in SERIES]
        assert [x["points"] for x in results] == [144, 120, 128, 80]
        assert all(x["points"] == x["FSPB"] for x in results)
        exhaustive()
