"""Paired, read-only audit of the frozen btmiss addition against project.
Run python3 -B notes/coverage.py [--through tNNNNNN] [--controls].
No server or new draws. No assertion that future plans must agree.
"""
import argparse
import difflib
import math
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("auto", "forced")
METRICS = ("pairs", "protocol_path", "shape", "startup", "total", "any_est", "B",
           "B_lower", "B_higher", "B_old", "B_new")
STEPS = ("all", "wide", "wide custom", "growth proxy", "positive D",
         "D <= 100", "sorted and target outside old groups")


def frozen_protocol():
    f = json.loads((ROOT / "frozen.json").read_bytes())
    assert f["target"] == "btmiss"
    assert f["protocol"]["protocol.py"] == "ec5aa8fd6e7899ccb81e1a2042cf083dff200b99d5d37ff896dd30768af51e75"
    for filename, digest in f["protocol"].items():
        assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest
    for v, digest in f["hashes"].items():
        assert sha256((ROOT / (v + ".patch")).read_bytes()).hexdigest() == digest
    # Unified-diff line numbers move when new code is inserted.
    def body(version):
        lines = (ROOT / (version + ".patch")).read_text(encoding="utf-8").splitlines()
        return [s for s in lines if not s.startswith("@@ ")]
    diff = difflib.SequenceMatcher(None, body("project"), body("btmiss"), autojunk=False)
    edits = [(op, j-i, b-a) for op, i, j, a, b in diff.get_opcodes() if op != "equal"]
    print("Patch edits excluding hunk headers", edits)
    sys.path.insert(0, str(ROOT))
    import protocol
    assert Path(protocol.__file__).resolve() == ROOT / "protocol.py"
    return f, protocol


def records(f, protocol, through):
    # The runner atomically publishes the summary after the complete raw file.
    # Take one snapshot of published filenames while further jobs can finish.
    files = sorted((ROOT / "summaries").glob("t*.json"))
    seen = 0
    last = None
    for filename in files:
        if through is not None and filename.stem > through:
            break
        row = json.loads(filename.read_bytes())
        if row["kind"] != "blind":
            continue
        key = row["id"]
        assert key == filename.stem and row["focus"] == f["target"]
        _, draw = protocol.spec(seen, "blind", [])
        assert all(row[field] == value for field, value in draw.items())
        order = f["versions"].copy()
        random.Random(78487 + int(key[1:])).shuffle(order)
        raw = load(key, f)
        assert row["order"] == raw["order"] == order
        assert row["patches"] == raw["patches"]
        assert all(raw[field] == value for field, value in draw.items())
        scores = protocol.score(raw)
        assert scores == row["scores"]
        seen += 1
        last = key
        yield key, raw, scores
    if not seen or through is not None and last != through:
        raise ValueError("No matching completed blind endpoint")


def load(key, f):
    raw = json.loads(gzip.decompress((ROOT / "records" / (key + ".json.gz")).read_bytes()))
    assert raw["patches"] == dict(base="9a96fa1fb5bb", **f["hashes"])
    return raw


def shape(plan):
    return (plan["Node Type"], plan.get("Index Name"), plan.get("Scan Direction"),
            tuple(shape(x) for x in plan.get("Plans", ())))


def compare(protocol, raw, name, reference):
    a, b = [raw["plans"][v][name] for v in (reference, "btmiss")]
    x, y = protocol.measure(a), protocol.measure(b)
    m, n = a["Plan"], b["Plan"]

    def estimates(z):
        return [(p["Startup Cost"], p["Total Cost"], p["Plan Rows"]) for p in protocol.walk(z)]

    flags = (1, x["path"] != y["path"], shape(m) != shape(n),
             m["Startup Cost"] != n["Startup Cost"], x["cost"] != y["cost"],
             estimates(m) != estimates(n), x["b"] != y["b"],
             x["b"] > y["b"], x["b"] < y["b"], x["b"], y["b"])
    description = " -> ".join(f"{z['Node Type']}/{w['path']} total={w['cost']} B={w['b']}"
                              for z, w in ((m, x), (n, y)))
    if estimates(m) != estimates(n) or shape(m) != shape(n):
        description += f" tree estimates={estimates(m)} -> {estimates(n)}"
    return dict(zip(METRICS, flags)), description


def sorted_groups(n, distinct):
    # SQL orders by a (fixed-width decimal prefix), then b,c,i. Group j
    # has n//D rows plus one iff 1 <= j <= n%D, since i starts at 1.
    left = n // 4
    old_groups = 0
    while left > 0:
        left -= n // distinct + int(1 <= old_groups <= n % distinct)
        old_groups += 1
    target = min(n, 12345) % distinct
    return old_groups, target


def screen(raw):
    """Nested table-level proxies, not an instrumented C call counter."""
    p = raw["params"]
    if p["family"] != "wide":
        return 1, ""
    if p["mode"] != "custom":
        return 2, ""
    physical = {t["relname"]: t for t in raw["physical"]}
    heap = physical["t"]
    # Relation scaling before CREATE INDEX t_by_id. For the later prefix
    # also allow a refresh to the generator's N. Neither is an AM trace.
    pages = heap["bytes"] // (raw["block"] * 1024)
    scaled = round(heap["reltuples"] * pages / heap["relpages"])
    prior = {physical[k]["reltuples"] for k in ("t_a", "t_u", "t_x") if k in physical}
    if not any(x >= 2 and max(scaled, p["n"]) - x > 1 for x in prior):
        return 3, ""
    d = next(z["n_distinct"] for z in raw["stats"] if z["attname"] == "a")
    if d is None or d <= 0:
        return 4, ""
    info = (f"{p['stats']} {p['layout']} D={d} Dgen={p['distinct']} "
            f"Nold={sorted(prior)} Nscaled={scaled}")
    if d > 100:
        return 5, info + " exceeds ordinary statistics target"
    witness = [f"{case}={rows}" for case, rows in bitmap_evidence(raw)]
    info += " project bitmap child rows " + (",".join(witness) or "unavailable")
    if p["stats"] == "stale" and p["layout"] == "sorted":
        groups, target = sorted_groups(p["n"], p["distinct"])
        info += f" old_groups={groups} target={target}"
        if target >= groups:
            return 7, info
    return 6, info


def bitmap_evidence(raw):
    # Avoid the final root row estimate and full unique-key probes. Each of
    # these forced paths has just one applicable index clause, on a.
    for case, doc in raw["plans"]["project"].items():
        query, forced, idx = case.partition("_force_")
        if not forced or idx not in ("t_x", "t_a", "t_u"):
            continue
        if idx == "t_u" and query != "prefix":
            continue
        for child in doc["Plan"].get("Plans", ()):
            if child["Node Type"] == "Bitmap Index Scan" and child["Index Name"] == idx:
                yield case, child["Plan Rows"]


def design(nloads):
    # Exact support of the *sorted* proxy, not a simulator of the patch.
    # No calls to protocol.spec for unseen loads.
    good = total = 0
    for n in (12000, 15000, 18437, 21319, 26667, 32453, 40000, 50001):
        for d in (1, 3, 7, 10, 19, 50, 239, 1000, n // 2, n):
            groups, target = sorted_groups(n, d)
            total += 1
            good += int(groups <= 100 and target >= groups)
    proxy = .54 * .5 * .25 * (1/3) * (3/9) * (good/total)
    # Simple upper bounds for the corresponding random-permutation event:
    # omit all copies of the target at small D, or draw from <=100 groups.
    small_bound = (.75 + 1/12000)**240
    big_log = math.log10(math.comb(50001, 100)) + 3000*math.log10(100/239 + 100/12000)
    print(f"Uniform permutation proxy bounds: D<=50 p<={math.ceil(small_bound*1e32)/1e32:.3g}, "
          f"D>=239 log10(p)<={math.ceil(big_log)}")
    print(f"Design, sorted proxy only: {good}/{total} (N,D), p={proxy:.8f}, "
          f"mean count={nloads*proxy:.3f}, iid P(zero)={(1-proxy)**nloads:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", metavar="tNNNNNN", help="last included blind record")
    parser.add_argument("--controls", action="store_true", help="separate pre-freeze positive controls")
    args = parser.parse_args()
    f, protocol = frozen_protocol()
    table = defaultdict(Counter)
    changed = defaultdict(set)
    steps, modes = Counter(), Counter()
    keys = []
    evidence = Counter()
    for key, raw, scores in records(f, protocol, args.through):
        keys.append(key)
        p = raw["params"]
        modes[p["family"], p["mode"], p.get("stats", "-")] += 1
        passed, info = screen(raw)
        steps.update(STEPS[:passed])
        if info:
            print("proxy", key, info)
        if passed >= 6:
            for query in scores:
                rows = [n for c, n in bitmap_evidence(raw) if c.startswith(query + "_force_")]
                outcome = "unobserved" if not rows else ("above one" if min(rows) > 1 else "one or less")
                evidence[outcome] += 1
        assert raw["plans"]["project"].keys() == raw["plans"]["btmiss"].keys()
        for name in raw["plans"]["btmiss"]:
            query, forced, _ = name.partition("_force_")
            kind = LABELS[bool(forced)]
            valid = all(z["valid"] for z in scores[query].values())
            if not valid and not forced:
                print("not eligible under protocol", key, name,
                      [v for v, z in scores[query].items() if not z["valid"]])
            delta, desc = compare(protocol, raw, name, "project")
            table[kind].update(delta)
            table[kind + " " + p["family"]].update(delta)
            if not forced:
                table["auto vs base"].update(compare(protocol, raw, name, "base")[0])
                if valid:
                    table["auto eligible"].update(delta)
            why = [k for k in METRICS[1:7] if delta[k]]
            if why:
                print("difference", key, name, ",".join(why), desc, "screen:", STEPS[passed-1])
                for k in why:
                    changed[kind, k].add(key)
    print("Completed blind loads", keys[0], "..", keys[-1], len(keys))
    for k in sorted(modes):
        print("family/mode/stats", *k, modes[k])
    for step in STEPS:
        print("screen", step, steps[step])
    print("D <= 100 proxy, forced bitmap evidence per query", dict(evidence))
    print("group | " + " ".join(METRICS))
    for k in sorted(table):
        print(k, "|", *(table[k][col] for col in METRICS))
    for kind in LABELS:
        print("changed loads", kind, *(f"{k}={len(changed[kind,k])}" for k in METRICS[1:7]))
    design(len(keys))
    if args.controls:
        print("Separate retests, excluded from every blind count")
        for key in ("t002542", "t002543"):
            assert json.loads((ROOT / "summaries" / (key + ".json")).read_bytes())["kind"] == "retest"
            raw = load(key, f)
            level, info = screen(raw)
            print("control", key, STEPS[level-1], info)
            for name in ("prefix", "prefix_force_t_u", "full_force_t_x", "any1_force_t_x"):
                print(key, name, compare(protocol, raw, name, "project")[1])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so validation remains active")
    main()
