"""Medians over clusters. Draw mirrored pairs jointly for the five builds."""
from collections import defaultdict
from itertools import product
from statistics import median, mean
import json
import random

import inputs
import allocperf
from evidence import require
from records import FULL, SHORT, life
from phases import save

BUILDS = tuple(inputs.BUILDS)
CONTRASTS = [
    ("native", "kpool"),
    ("native", "kfixed"), ("native", "kplus"), ("native", "klinear"),
    ("kpool", "kfixed"), ("kpool", "kplus"), ("kpool", "klinear"),
    ("kfixed", "kplus"), ("kfixed", "klinear"), ("kplus", "klinear"),
]
DRAWS = 2500
SEED = 181227
PRIMARY = ("autocommit", 100)


def collect(rows, out):
    perf = defaultdict(dict)
    short = defaultdict(dict)
    plans, parts = [], []
    for stage, job, row in rows:
        case, arm, build, rep = job
        steps = row["catalog"]["steps"]
        if stage in FULL:
            i = FULL.index(stage) * 2 + rep
            x = steps["perf"]
            path, decision = allocperf.check_client(x, build, job)
            p = x["plans"][1][0]["Plan"]
            plans.append(dict(case=case, build=build, run=i, path=path, decision=decision,
                              u=p.get("First TIDs"), v=p.get("V TIDs"),
                              after_deallocate=x["memory3"][1]))
            for m, mode in enumerate(allocperf.MODES):
                for pct in allocperf.SHARES:
                    sample = [z for z in x["batches"] if z[:2] == [m, pct]]
                    perf[mode, pct][case, build, i] = tuple(
                        mean(z[3] for z in sample if z[2] == a) for a in (0, 1))
        elif stage in SHORT:
            i = SHORT.index(stage) * 2 + rep
            runs = defaultdict(list)
            for key, values in life.check(steps["horizon"], job):
                runs[key].append(values)
            for mode, k, n in product(life.MODES, (7, 8), life.POINTS):
                pair = []
                for a in (0, 1):
                    sample = runs[mode, k, n, a]
                    require(len(sample) == 2, job)
                    values = list(map(mean, zip(*sample)))
                    parts.append(dict(case=case, build=build, run=i, mode=mode,
                                      key=k, calls=n, arm=a, **dict(zip(life.FIELDS, values))))
                    pair.append(values[5] / n)
                short[mode, k, n][case, build, i] = tuple(pair)
    require(len(plans) == 900 and len(parts) == 9600, "client coverage")
    require(len(perf) == 16 and len(short) == 24, "missing condition")
    save(out, "plans.csv", plans)
    save(out, "connections.csv", parts)
    return perf, short, plans


def medians(data, c, pairs):
    # Return the column for the enabled statement on each build.
    ids = [2 * p + j for p in pairs for j in (0, 1)]
    return [median(data[c, b, i][1] for i in ids) for b in BUILDS]


def draws(n, pairs, count=DRAWS):
    # Each element identifies one ordered sample of pairs, with replacement.
    rng = random.Random(SEED)
    return [rng.choices(range(pairs ** pairs), k=n) for _ in range(count)]


def ordered_sum(values):
    # The published CSV used left-to-right addition. Built-in sum on
    # floats changed in Python 3.12. Keep the saved endpoints identical.
    total = 0.0
    for value in values:
        total += value
    return total


def resample(data, cases, pairs, samples):
    cache = [[medians(data, c, p) for p in product(range(pairs), repeat=pairs)]
             for c in cases]
    for sample in samples:
        yield list(map(ordered_sum, zip(*(a[i] for a, i in zip(cache, sample)))))


def gain(base, test):
    return 100 * (base - test) / base


def summarize(data, cases, pairs, condition, samples):
    require(set(data) == set(product(cases, BUILDS, range(2 * pairs))), condition)
    rows = []
    summary = {}
    for c, b in product(cases, BUILDS):
        x = [data[c, b, i] for i in range(2 * pairs)]
        a, t = map(median, zip(*x))
        net = median(u - v for u, v in x)
        rows.append(dict(**condition, case=c, build=b, off_us=a, on_us=t, paired_us=net))
        summary[c, b] = a, t, net
    stats = []
    for b in BUILDS:
        a, t, delta = map(mean, zip(*(summary[c, b] for c in cases)))
        stats.append(dict(**condition, build=b, off_us=a, on_us=t,
                          paired_us=delta, paired_pct=100 * delta / a))
    dist = list(resample(data, cases, pairs, samples))
    # Exploratory check for drift shared by a whole order. Give all
    # histories the same draw and enumerate the 27 (short, four) draws.
    joint = {p: list(map(ordered_sum, zip(*(medians(data, c, p) for c in cases))))
             for p in product(range(pairs), repeat=pairs)}
    per_pair = [joint[(i,) * pairs] for i in range(pairs)]
    contrasts = []
    for base, test in CONTRASTS:
        i, j = BUILDS.index(base), BUILDS.index(test)
        x, y = stats[i]["on_us"], stats[j]["on_us"]
        effect = gain(x, y)
        changes = [gain(summary[c, base][1], summary[c, test][1]) for c in cases]
        boot = sorted(gain(r[i], r[j]) for r in dist)
        lo, hi = boot[len(boot) // 40], boot[len(boot) * 39 // 40]
        separate = [gain(r[i], r[j]) for r in per_pair]
        together = [gain(r[i], r[j]) for r in joint.values()]
        verdict = "open"
        if abs(effect) >= 1 and (lo > 0 or hi < 0):
            verdict = test if effect > 0 else base
        contrasts.append(dict(**condition, baseline=base, build=test, cases=len(cases),
            baseline_us=x, tested_us=y, saved_us=x-y, gain_pct=effect,
            low=lo, high=hi, verdict=verdict,
            worst=cases[changes.index(min(changes))], worst_pct=min(changes),
            losses5=sum(v <= -5 for v in changes), wins5=sum(v >= 5 for v in changes),
            within_difference_us=stats[j]["paired_us"]-stats[i]["paired_us"],
            pair_min_pct=min(separate), pair_max_pct=max(separate),
            joint_min_pct=min(together), joint_max_pct=max(together),
            joint_draws=len(together), joint_faster=sum(x > 0 for x in together)))
    return rows, stats, contrasts


def reduce_grid(grid, out, *, short=False):
    pairs = 2 if short else 3
    cases = sorted(inputs.SHORT if short else inputs.grid())
    name = "short" if short else "warm"
    keys = ("mode", "key", "calls") if short else ("mode", "pct")
    samples = draws(len(cases), pairs)
    tables = [[], [], []]
    for condition in sorted(grid):
        series = summarize(grid[condition], cases, pairs, dict(zip(keys, condition)), samples)
        for table, records in zip(tables, series):
            table.extend(records)
    for suffix, rows in zip(("cases", "mean", "diff"), tables):
        save(out, name + "-" + suffix + ".csv", rows)
    return tables


def costs(contrasts, out):
    cost = json.loads((inputs.OLD / "tables/training-cost.json").read_bytes())
    seconds = dict(native=0, kpool=0, kfixed=0,
                   kplus=cost["total_s"], klinear=cost["total_s"] + cost["linear_seconds"])
    rows = []
    for r in contrasts:
        fee = seconds[r["build"]] - seconds[r["baseline"]]
        saving = r["saved_us"]
        rows.append(dict(mode=r["mode"], pct=r["pct"], baseline=r["baseline"],
                         build=r["build"], setup_s=fee, saved_us=saving,
                         break_even_million=fee/saving if saving > 0 else None,
                         at_100M_s=saving*100-fee, at_1B_s=saving*1000-fee,
                         verdict=r["verdict"]))
    save(out, "payback.csv", rows)
    return rows


def by_case(data, plans, out):
    decisions = defaultdict(set)
    for p in plans:
        decisions[p["case"], p["build"]].add((p["path"], p["decision"]))
    rows = []
    for case in sorted(inputs.grid()):
        values = medians(data, case, range(3))
        row = dict(case=case)
        for b, t in zip(BUILDS, values):
            options = sorted(decisions[case, b])
            row[b + "_us"] = t
            if b not in ("native", "kpool"):
                row[b + "_path"] = "/".join(sorted({k for k, why in options}))
                row[b + "_reason"] = "/".join(sorted({why for k, why in options}))
        row["plus_over_fixed_pct"] = gain(row["kfixed_us"], row["kplus_us"])
        rows.append(row)
    save(out, "primary.csv", rows)
    return rows
