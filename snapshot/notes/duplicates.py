"""Count repeated settings and parent chains in published trial summaries.

python3 notes/duplicates.py [--through 401] [--json]
Only reads summaries/tNNNNNN.json. No trial generation, server or lab imports.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import re
import statistics


ROOT = Path(__file__).resolve().parents[1]


def setting(row):
    """Keep every experimental input, including seed, block size, mode and rpc."""
    return row["block"], json.dumps(row["params"], sort_keys=True, allow_nan=False)


def group(row):
    phase = "blind" if row["kind"] == "blind" else "explore"
    return phase, tuple(sorted(row["order"])), row["focus"]


def read_summaries(folder, through):
    files = sorted(f for f in folder.glob("t*.json") if re.fullmatch(r"t\d{6}", f.stem))
    if through is not None:
        files = [f for f in files if int(f.stem[1:]) <= through]
        if len(files) != through + 1:
            raise ValueError(f"incomplete snapshot through t{through:06d}")
    if not files:
        raise ValueError(f"no completed summaries in {folder}")
    for i, f in enumerate(files):
        row = json.loads(f.read_bytes())
        if f.stem != f"t{i:06d}" or row["id"] != f.stem:
            raise ValueError(f"missing or inconsistent ID at {f.name}")
        yield row


def outcomes(rows, versions):
    """Same query eligibility, buffer ratios and nearest-rank p95 as report.py."""
    pairs = [(r["id"], q, z) for r in rows for q, z in r["scores"].items()
             if all(x["valid"] for x in z.values())]
    stats = dict(loads=len(rows), distinct=len({setting(r) for r in rows}),
                 eligible_loads=len({i for i, _, _ in pairs}),
                 queries=sum(len(r["scores"]) for r in rows), eligible_queries=len(pairs),
                 results={})
    if not pairs:
        return stats
    for v in versions:
        values = sorted(z[v]["regret"] for _, _, z in pairs)
        ratios = [z[v]["b"] / z["base"]["b"] for _, _, z in pairs]
        uid, q, _ = max(pairs, key=lambda x: x[2][v]["regret"])
        stats["results"][v] = dict(
            median=statistics.median(values), p95=values[math.ceil(0.95 * len(values)) - 1],
            max_R=values[-1], witness=[uid, q],
            better=sum(x < 1 for x in ratios), equal=sum(x == 1 for x in ratios),
            worse=sum(x > 1 for x in ratios), worst_to_base=max(ratios),
            max_excess=max(z[v]["excess"] for _, _, z in pairs))
    return stats


def analyze(rows):
    groups, runs = defaultdict(list), defaultdict(list)
    roots, previous, first = {}, {}, {}
    owner, membership = {}, defaultdict(set)
    repeats, unchanged = Counter(), []
    for r in rows:
        k, g, i = setting(r), group(r), r["id"]
        if k in first:
            repeats[r["kind"]] += 1
        else:
            first[k], owner[k] = i, g
        if r["kind"] in ("neighbor", "retest"):
            parent = r["parent"]
            if parent not in roots:
                raise ValueError(f"{i}: missing earlier parent {parent}")
            roots[i] = roots[parent]
            if previous[parent] == k and r["kind"] == "neighbor":
                unchanged.append(i)
            if previous[parent] != k and r["kind"] == "retest":
                raise ValueError(f"{i}: retest parameters differ from {parent}")
        else:
            roots[i] = i
        previous[i] = k
        groups[g].append(r)
        runs[k].append(i)
        membership[k].add(g)
    keys = {g: {setting(r) for r in rs} for g, rs in groups.items()}
    shared = {k for k, gs in membership.items() if len(gs) > 1}
    within = sum(len(groups[g]) - len(keys[g]) for g in groups)
    roots_by_group = {g: {roots[r["id"]] for r in rs} for g, rs in groups.items()}
    draws = [r for r in rows if r["kind"] in ("grid", "blind")]
    codes = {g: f"G{i}" for i, g in enumerate(groups, 1)}
    info = dict(first_id=rows[0]["id"], last_id=rows[-1]["id"], loads=len(rows),
                queries=sum(len(r["scores"]) for r in rows),
                kinds=dict(Counter(r["kind"] for r in rows)),
                distinct=len(runs), repeated_settings=sum(len(x) > 1 for x in runs.values()),
                repeat_loads=len(rows) - len(runs), repeat_kinds=dict(repeats),
                within_group_repeats=within, cross_group_repeats=len(rows) - len(runs) - within,
                shared_settings=len(shared), loads_on_shared=sum(len(runs[k]) for k in shared),
                parent_roots=len(set(roots.values())),
                distinct_root_settings=len({previous[i] for i in roots.values()}),
                draws=len(draws), distinct_draws=len({setting(r) for r in draws}),
                unchanged_neighbors=unchanged,
                duplicates=[ids for ids in runs.values() if len(ids) > 1],
                groups={}, overlaps=[])
    for a, b in combinations(groups, 2):
        common = keys[a] & keys[b]
        common_roots = roots_by_group[a] & roots_by_group[b]
        if common or common_roots:
            info["overlaps"].append(dict(a=codes[a], b=codes[b], settings=len(common),
                                         roots=len(common_roots)))
    search = {}
    for r in rows:
        if r["kind"] != "blind":
            search.setdefault(setting(r), r["id"])
    held = [r for r in rows if r["kind"] == "blind"]
    if held:
        known = [r for r in held if setting(r) in search]
        info["holdout"] = dict(loads=len(held), distinct=len({setting(r) for r in held}),
                               seen_loads=len(known), seen_distinct=len({setting(r) for r in known}),
                               novel_loads=len(held) - len(known),
                               novel_distinct=len({setting(r) for r in held} - search.keys()))
    for g, rs in groups.items():
        phase, versions, focus = g
        gkeys = keys[g]
        sampled = [r for r in rs if r["kind"] in ("grid", "blind")]
        details = dict(phase=phase, versions=versions, focus=focus, first_id=rs[0]["id"],
                       last_id=rs[-1]["id"], loads=len(rs), distinct=len(gkeys),
                       within_repeats=len(rs) - len(gkeys), shared_settings=len(gkeys & shared),
                       new_settings=sum(owner[k] == g for k in gkeys),
                       parent_roots=len(roots_by_group[g]), draws=len(sampled),
                       distinct_draws=len({setting(r) for r in sampled}),
                       kinds=dict(Counter(r["kind"] for r in rs)))
        if phase == "blind":
            # Keep every draw on the official subset, including repeats within
            # the holdout. Novelty is an additional descriptive split only.
            familiar = [r for r in rs if setting(r) in search]
            novel = [r for r in rs if setting(r) not in search]
            details["overlap_search"] = dict(
                loads=len(familiar), distinct=len(gkeys & search.keys()),
                matches={r["id"]: search[setting(r)] for r in familiar})
            details["all"] = outcomes(rs, versions)
            details["novel"] = outcomes(novel, versions)
            details["seen"] = outcomes(familiar, versions)
        info["groups"][codes[g]] = details
    return info


def show(info):
    print(info["first_id"], "..", info["last_id"])
    for k, v in info.items():
        if k not in ("groups", "overlaps", "duplicates", "first_id", "last_id"):
            print(k, v)
    print("\ngroup phase focus loads distinct within_repeats new_settings shared_settings "
          "parent_roots draws versions")
    for name, g in info["groups"].items():
        print(name, *(g[k] for k in ("phase", "focus", "loads", "distinct", "within_repeats",
                                     "new_settings", "shared_settings", "parent_roots", "draws")),
              ",".join(g["versions"]))
    print("\ngroup pair, shared settings, shared parent roots (double zeroes omitted)")
    for pair in info["overlaps"]:
        print(pair["a"], pair["b"], pair["settings"], pair["roots"])
    for name, g in info["groups"].items():
        if g["phase"] != "blind":
            continue
        print("\n", name, "overlap with search", g["overlap_search"], sep=" ")
        for key in ("all", "novel", "seen"):
            z = g[key]
            print(name, key, {k: v for k, v in z.items() if k != "results"})
            for v, metrics in z["results"].items():
                print(" ", v, json.dumps(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, help="last inclusive numeric trial ID, e.g. 401")
    parser.add_argument("--json", action="store_true", help="include duplicate ID lists")
    args = parser.parse_args()
    result = analyze(list(read_summaries(ROOT / "summaries", args.through)))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        show(result)
