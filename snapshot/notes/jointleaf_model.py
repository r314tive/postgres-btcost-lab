"""Post-hoc cross-family test. Run python -B notes/jointleaf_model.py.
The prediction uses one warm EXPLAIN of the original path, from a separate series.
Only the verification pass reads the corresponding lab_meter counters.
"""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import gzip
import json
import math

ROOT = Path(__file__).resolve().parents[1] / "evidence"
KEYS = range(1, 9)


def read(series, tag):
    with gzip.open(ROOT / f"density_{series}-{tag}.json.gz", "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["params"]["tag"] == tag
    return data


def part(data, build):
    result, = [p for p in data["parts"] if p["v"] == build]
    return zip(data["labels"], result["plans"], strict=True)


def signature(doc):
    p = doc["Plan"]
    assert (p["Node Type"], p["Index Name"], p["Scan Direction"]) == (
        "Index Scan", "t_by_id", "Forward")
    assert p["Actual Rows"] == p["Actual Loops"] == 1
    assert p["Shared Read Blocks"] == 0
    return p["Shared Hit Blocks"] + p["Shared Read Blocks"], p["Index Searches"]


def pilot(data):
    doc, = [d for label, d in part(data, "base") if label == ["i", 1, 0, 0]]
    b, s = signature(doc)
    block = data["params"]["block"]
    size = 1024 * block
    capacity = (size - 48 - size // 10) // 28
    pages = max(0, b - 2*s - 2)
    return dict(block=block, b=b, s=s, pages=pages, f=pages * capacity,
                t=round(1000*doc["Execution Time"]),
                cost=round(1000*(doc["Planning Time"] + doc["Execution Time"])))


def by_design(series, p):
    """Alternative, genuinely timing-free forecast for the two laboratory families.
    These inputs describe how the fixtures were generated, not PostgreSQL statistics.
    """
    cap = {8: 261, 32: 1051}[p["block"]]
    if series == "twins":
        m = p["m"]
        j = {"early": 0, "all": 0, "packed": 0, "middle": m//2,
             "late": m-1, "none": m}[p["layout"]]
        return cap*max(0, m-j-2)
    assert series == "pairs"
    n = p["n"]
    # H head tenants, R new tail rows, from density_fresh.DESIGN.
    h, fresh = {31760: (1, 8064), 46820: (2, 14976), 65620: (3, 23232)}[n]
    first = n - fresh - 4*(p["k"]-h)
    assert cap - first % cap >= 4*4
    return cap*max(0, math.ceil(n/cap) - first//cap - 2)


def verify(data, target, row):
    """Diagnostics only. Fail on any unaccounted change, never drop observations."""
    def physical(d):
        return [{k: v for k, v in p.items() if k != "relfilenode"} for p in d["physical"]]
    assert data["bins"]["base"] == target["bins"]["base"]
    assert data["stats"] == target["stats"] and physical(data) == physical(target)
    count = Counter()
    for build in ("base", "btmeter"):
        for (arm, k, i, meter), doc in part(data, build):
            if arm != "i" or i < 0:
                continue
            if not meter:
                assert signature(doc) == (row["b"], row["s"])
            elif build == "btmeter":
                event = doc["Plan"]
                assert len(event) == 18
                assert event[5] == row["b"] - row["s"] - 1
                assert event[17] == row["f"]
                count[k] += 1
    assert count == {k: 5 for k in KEYS}


def group(series):
    for path in sorted(ROOT.glob(f"density_{series}-*.json.gz")):
        tag = path.name.removeprefix(f"density_{series}-").removesuffix(".json.gz")
        data = read(series, tag)
        row = dict(tag=tag, series=series, **pilot(data))
        if series != "scan":
            assert by_design(series, data["params"]) == row["f"]
        target = read("amrun", tag)
        p = target["params"]
        row.update(n=p["n"], layout=p["layout"],
                   base_first=p["order"].index("base") < p["order"].index("btleafline"))
        for build in ("base", "btleafline", "btleafhint"):
            samples = defaultdict(list)
            for (arm, k, i), doc in part(target, build):
                if i < 0:
                    continue
                assert arm == "i" and signature(doc) == (row["b"], row["s"])
                us = 1000 * doc["Execution Time"]
                assert abs(us - round(us)) < 1e-8
                samples[k].append(round(us))
            assert all(len(samples[k]) == 9 for k in KEYS)
            row[build] = [median(samples[k]) for k in KEYS]
        for field, build in (("y", "btleafline"), ("hint", "btleafhint")):
            row[field] = [t - u for t, u in zip(row["base"], row[build])]
        verify(data, target, row)
        yield row


def fit(rows, feature="f"):
    """Zero-intercept OLS. Unit is microseconds per feature unit."""
    return sum(r[feature]*mean(r["y"]) for r in rows) / sum(r[feature]**2 for r in rows)


def metrics(name, rows, coef, feature="f", keys=KEYS, field="y"):
    points = [(coef*r[feature], r[field][k-1], r["tag"], k) for r in rows for k in keys]
    errors = [p-y for p, y, _, _ in points]
    ordered = sorted(map(abs, errors))
    result = (sum(x[0] for x in points), sum(x[1] for x in points), mean(errors),
              mean(ordered), math.sqrt(mean(e*e for e in errors)),
              ordered[math.ceil(0.95 * len(errors))-1], ordered[-1])
    print(f"{name:16s} {len(points):3d}", *(f"{v:9.3f}" for v in result))
    return max(points, key=lambda x: abs(x[0]-x[1]))


def wire(r, mode):
    """Median of 14 batch times per build. No path inference from measured times."""
    data = read("leafwire", r["tag"])
    times = defaultdict(list)
    for p in data["parts"]:
        batches = defaultdict(list)
        for (i, label, k), doc in zip(data["labels"], p["plans"], strict=True):
            if i < 0 or mode != label:
                continue
            v = doc["Plan"]
            if k:
                assert v["n"] == 1
                batches[i].append(v["ns"])
            else:
                assert (v["C"], v["G"]) == (8, 0)
        assert len(batches) == 7 and all(len(xs) == 8 for xs in batches.values())
        times[p["v"]].extend(sum(xs) for xs in batches.values())
    assert len(times["base"]) == len(times["btleafline"]) == 14
    return (median(times["base"]) - median(times["btleafline"])) / 1000


def routes(r):
    # The unmodified server's custom-plan choices on another recording.
    data = read("eval", r["tag"])
    keys = defaultdict(set)
    for (arm, k, i), d in part(data, "base"):
        if arm == "native" and i >= 0:
            p = d["Plan"]
            keys[k].add(p.get("Index Name") == "t_by_id" and p["Node Type"] == "Index Scan")
    assert all(len(keys[k]) == 1 for k in KEYS)
    return [k for k in KEYS if keys[k] == {True}]


def clients(test, beta):
    twins = [r for r in test if r["series"] == "twins" and
             r["layout"] in ("none", "early", "middle", "late")]
    paths = {r["block"]: routes(r) for r in twins if r["layout"] == "early"}
    assert paths == {32: [7, 8], 8: [5, 6, 7, 8]}
    assert all(routes(r) == paths[r["block"]] for r in twins if r["layout"] == "late")
    print("wire: table, predicted vs observed, forced I then auto, us per batch")
    delta = {"i": [], "auto": []}
    for r in twins:
        for mode, use in [("i", 8), ("auto", len(paths[r["block"]]))]:
            delta[mode].append((beta*r["f"]*use, wire(r, mode)))
        print(r["tag"], *(f"{v:.2f}" for m in delta for v in delta[m][-1]))
    for mode, pairs in delta.items():
        p, y = zip(*pairs)
        print("wire", mode, "sum predicted, observed, MAE", sum(p), sum(y),
              mean(abs(a-b) for a,b in pairs))


def main():
    train = list(group("scan"))
    assert len(train) == 16 and sum(r["f"] > 0 for r in train) == 9
    compare = {x: fit(train, x) for x in ("f", "b", "pages", "t", "n")}
    beta = compare["f"]
    robust = median(mean(r["y"])/r["f"] for r in train if r["f"])
    print("OLS ns, median ns", beta*1000, robust*1000)
    print("exclude one population", [1000*fit([r for r in train if r["n"] != n])
                                      for n in sorted({r["n"] for r in train})])
    for key in ("block", "base_first"):
        print("slope by", key, {x: 1000*fit([r for r in train if r[key] == x])
                                for x in sorted({r[key] for r in train})})
    pairs, twins = list(group("pairs")), list(group("twins"))
    test = pairs + twins
    assert len(pairs) == 10 and len(twins) == 12
    assert len({r["tag"] for r in train + test}) == 38
    # Conditional bound for reporting rounded to nearest microsecond.
    # Difference of two medians then has <= 1 us rounding uncertainty.
    d_beta = sum(r["f"] for r in train) / sum(r["f"]**2 for r in train)
    d_total = len(KEYS) * sum(1 + d_beta * r["f"] for r in test)
    print("worst rounding alone, ns/position and total us", 1000*d_beta, d_total)
    print("minimum positive pages by block",
          {b: min(r["pages"] for r in test if r["block"] == b and r["pages"])
           for b in (8, 32)})
    for data in (train, test, train+test):
        print(len(data), "tables, base, line, hint, F",
              *(sum(sum(r[k]) for r in data) for k in ("base", "btleafline", "btleafhint")),
              8*sum(r["f"] for r in data))
    print("group              n predicted  observed      bias       MAE      RMSE"
          "       P95       max  (us)")
    for name, data in [("train", train), ("pairs", pairs), ("twins", twins),
                       ("8 KiB", [r for r in test if r["block"] == 8]),
                       ("32 KiB", [r for r in test if r["block"] == 32]),
                       ("F=0", [r for r in test if not r["f"]]),
                       ("F>0", [r for r in test if r["f"]])]:
        metrics(name, data, beta)
    worst = metrics("test", test, beta)
    metrics("keys 2..8", test, beta, keys=range(2, 9))
    metrics("robust", test, robust)
    for feature in ("b", "pages", "t", "n"):
        metrics(feature, test, compare[feature], feature)
    metrics("hint transfer", test, beta, field="hint")
    print("worst", worst)
    print("sign by F>0", Counter((bool(r["f"]), (y>0)-(y<0)) for r in test for y in r["y"]))
    print("pilot total us", sum(r["cost"] for r in test),
          "calls until repayment", Counter(math.floor(r["cost"]/(r["f"]*beta))+1
                                             for r in test if r["f"]))
    print("table, B, S, F, predicted, observed line, observed hint")
    for r in train + test:
        print(r["tag"], r["b"], r["s"], r["f"], round(beta*r["f"], 3),
              mean(r["y"]), mean(r["hint"]))
    cells = {r["layout"]: r for r in twins if r["block"] == 32}
    for field, names in (("y", ("early", "middle", "late")),
                         ("hint", ("all", "early", "packed"))):
        values = [mean(cells[k][field]) for k in names]
        print("absolute lower bound", field, names, (max(values)-min(values))/2)
    print("predicted us per full leaf", 261*beta, 1051*beta)
    clients(test, beta)


if __name__ == "__main__":
    main()
