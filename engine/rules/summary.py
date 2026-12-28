"""Write a short report for one run. All times are computed from receipts."""
from statistics import mean
from measure import BUILDS, CONTRASTS, PRIMARY, gain
from records import life


def pct(x):
    return f"{x:+.3f}%" if 0 < abs(x) < .005 else f"{x:+.2f}%"


def band(r):
    return f"{r['low']:+.2f} to {r['high']:+.2f}%"


def report(warm, short, plans, bills, cases, limits, risks):
    _, means, diffs = warm
    _, _, lifetimes = short
    def find(mode, q, base, test):
        return next(x for x in diffs if (x["mode"], x["pct"], x["baseline"], x["build"]) ==
                    (mode, q, base, test))

    result = find(*PRIMARY, "kfixed", "kplus")
    r = result
    direction = "more" if r["gain_pct"] < 0 else "less"
    text = ["# Do I need the confidence table?", "",
            "I compared the fitted rule (kplus) with two fixed thresholds (kfixed).",
            "The primary test was a warmed autocommit call for key 7.", "",
            f"With the same allocator, kfixed took {r['baseline_us']:.2f} µs per call",
            f"and kplus took {r['tested_us']:.2f} µs. The table used {abs(r['gain_pct']):.2f}% {direction} time.",
            f"The paired 95% interval for the saving was {band(r)}."]
    verdict = r["verdict"]
    if verdict == "open":
        text.append("The predefined rule leaves the order open.")
    else:
        text.append(f"The predefined rule favours {verdict} on this test.")
    text.extend(["", "## What changed?", "",
        "U is the original unique code index. V is the version index.",
        "I measured the time on the client through receipt and checking of the row.",
        "Refusing V after a probe still costs time. Each history has equal weight.", "",
        "| Build | µs per call | Saving vs PG | Worst vs PG | Losses ≥5% |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| native | {find(*PRIMARY, 'native', 'kpool')['baseline_us']:.2f} | — | — | — |"])
    for b in BUILDS[1:]:
        r = find(*PRIMARY, "native", b)
        text.append(f"| {b} | {r['tested_us']:.2f} | {pct(r['gain_pct'])} | "
                    f"{r['worst']} ({pct(r['worst_pct'])}) | {r['losses5']} / {r['cases']} |")
    text.extend(["", "Positive savings mean less time. kpool keeps the original plan with",
        "batch reuse. kfixed, kplus and klinear share that storage, the statistics",
        "veto, the four-step limit and the hints. Only two decision functions differ.", "",
        "| Test vs reference | Saved, µs | Saving | Interval | Worst saving | Losses ≥5% |",
        "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for a, b in CONTRASTS:
        if a == "native":
            continue
        r = find(*PRIMARY, a, b)
        text.append(f"| {b} vs {a} | {r['saved_us']:+.3f} | {pct(r['gain_pct'])} | {band(r)} | "
                    f"{r['worst']} ({pct(r['worst_pct'])}) | {r['losses5']} |")
    aa = {x["build"]:x["paired_us"] for x in means if (x["mode"], x["pct"]) == PRIMARY}
    text.extend(["", "In each cluster I timed the original plan (A) and the test (B).",
        "I subtracted B from A for each cluster, then took the median",
        "of the six differences per history, then averaged over histories.",
        f"The A/A controls gave {aa['native']:+.3f} µs on native and {aa['kpool']:+.3f} µs on kpool.",
        f"The difference of the within-session savings for kplus and kfixed was",
        f"{result['within_difference_us']:+.3f} µs. Across the three order pairs, the direct",
        f"saving ranged from {pct(result['pair_min_pct'])} to {pct(result['pair_max_pct'])}.", "",
        "As a check for shared drift I also gave all 30 histories the same",
        "draw of three order pairs, with replacement. Over all 27 ordered",
        f"draws the saving ranged from {pct(result['joint_min_pct'])} to {pct(result['joint_max_pct'])}.",
        "These extremes are a sensitivity check, separate from the interval above.", "",
        "## Did the rules even choose the same index?", "",
        "These paths come from EXPLAIN after warm-up, before the timed blocks.",
        "I did not log every timed call.", "",
        "| kfixed → kplus | Histories | kfixed, µs | kplus, µs | Saving |",
        "| --- | ---: | ---: | ---: | ---: |"])
    def path(x):
        return x["kfixed_path"], x["kplus_path"]
    for a, b in sorted(set(map(path, cases))):
        group = [x for x in cases if path(x) == (a, b)]
        u, v = [mean(x[k+"_us"] for x in group) for k in ("kfixed", "kplus")]
        text.append(f"| {a} → {b} | {len(group)} | {u:.2f} | {v:.2f} | {pct(gain(u,v))} |")
    text.extend(["", "[All 30 histories](tables/primary.csv) include klinear and the reason",
        "given for each path. A combined path label would indicate that the",
        "observed path changed between rounds.", "",
        "## Other mixes", "",
        "The three columns after PostgreSQL compare each rule with storage",
        "reuse alone. The last column compares kplus directly with kfixed.", "",
        "| Protocol | Key 7 | PG, µs | kfixed | kplus | klinear | kplus vs kfixed |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for mode in ("autocommit", "sequential", "pipe8", "pipe120"):
        for q in (0, 10, 50, 100):
            pg = find(mode, q, "native", "kpool")["baseline_us"]
            result = [pct(find(mode, q, "kpool", b)["gain_pct"]) for b in BUILDS[2:]]
            result.append(pct(find(mode, q, "kfixed", "kplus")["gain_pct"]))
            text.append(f"| {mode} | {q}% | {pg:.2f} | " + " | ".join(result) + " |")
    text.extend(["", "Except in autocommit, one transaction contains 120 calls. The timer",
        "includes BEGIN and COMMIT. Pipeline figures divide elapsed block time by 120.",
        "They describe throughput. A particular reply may take longer.", "",
        "## A new connection", "",
        "I timed connection, preparation, calls with row checks and deallocation",
        "on ten histories. Each entry is µs per call on key 7. The interval",
        "compares kplus with kfixed. Key 8 and all contrasts are in",
        "[short-diff.csv](tables/short-diff.csv).", "",
        "| Protocol | Calls | PG | kpool | kfixed | kplus | klinear | Saving | Interval |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for mode in life.MODES:
        for n in life.POINTS:
            group = [x for x in lifetimes if (x["mode"], x["key"], x["calls"]) == (mode,7,n)]
            values = {x["build"]: x["tested_us"] for x in group}
            values["native"] = next(x["baseline_us"] for x in group if x["baseline"] == "native")
            r = next(x for x in group if (x["baseline"], x["build"]) == ("kfixed", "kplus"))
            text.append(f"| {mode} | {n} | " + " | ".join(f"{values[b]:.2f}" for b in BUILDS) +
                        f" | {pct(r['gain_pct'])} | {band(r)} |")
    size = max(p["after_deallocate"] for p in plans)
    text.extend(["", "The first five calls, or the whole run if shorter, used custom",
        "plans. Later calls used generic plans. A difference on the first five",
        "calls cannot come from switching indexes in a generic plan.",
        "I excluded the plan counters and closing the connection from the timer.",
        "In the warmed tests the largest",
        f"retained allocation after DEALLOCATE ALL was {size:,} bytes per backend.", "",
        "## Does the fitted rule repay training?", "",
        "I charged for the earlier Workbench training interval and the measured",
        "fit once, plus calibration for klinear. kfixed requires no fitting.",
        "This prices the measured training procedure. It excludes development,",
        "choosing the thresholds, compilation, maintenance and future refits.", "",
        "| Key 7 only | Test vs reference | Setup, s | Saved, µs | Net after 100M calls, s |",
        "| --- | --- | ---: | ---: | ---: |"])
    for r in bills:
        if r["pct"] == 100 and (r["baseline"] == "kfixed" or
                (r["mode"] == "autocommit" and r["baseline"] == "native")):
            text.append(f"| {r['mode']} | {r['build']} vs {r['baseline']} | {r['setup_s']:.3f} | "
                        f"{r['saved_us']:+.3f} | {r['at_100M_s']:+.1f} |")
    bill = next(r for r in bills if (r["mode"], r["pct"]) == PRIMARY and
                (r["baseline"], r["build"]) == ("native", "kplus"))
    if bill["break_even_million"] is not None:
        text.extend(["", "At the autocommit point estimate, kplus would need",
            f"{bill['break_even_million']:.1f} million key 7 calls to repay training against native."])
    text.extend(["", "Net time equals millions of calls times µs saved, less the one-time",
        "cost in seconds. [Payback](tables/payback.csv) divides by positive point",
        "estimates only. If the interval covers zero a finite estimate is unreliable.", "",
        "## How much does placement matter?", "",
        "This last check is exploratory. Keep the 30 histories equally busy and",
        "the overall share of key 7 fixed. Allow each history to use any one of",
        "the four measured shares. These are possible extrema of kplus savings",
        "against kfixed before charging for fitting.", "",
        "| Protocol | Key 7 | Worst | Equal shares | Best |",
        "| --- | ---: | ---: | ---: | ---: |"])
    for r in limits:
        if r["baseline"] != "kfixed" or r["build"] != "kplus" or r["pct"] not in (10, 50):
            continue
        mid = find(r["mode"], r["pct"], "kfixed", "kplus")["gain_pct"]
        text.append(f"| {r['mode']} | {r['pct']}% | {pct(r['worst_gain'])} | "
                    f"{pct(mid)} | {pct(r['best_gain'])} |")
    text.extend(["", "The [assignments](tables/sensitivity.csv) use the measured medians",
        "without interpolation. [Regret](tables/regret.csv) charges training",
        "once and compares one build for the entire mix against the best single",
        "build in hindsight. These calculations hold the timings fixed.", "",
        "I also asked which build minimises the worst extra time for 100 million",
        "autocommit calls. Each local share must be 0%, 10%, 50% or 100%.", "",
        "| Overall share | Build | Largest loss, s | Against |",
        "| --- | --- | ---: | --- |"])
    for r in risks:
        if r["mode"] == "autocommit" and r["calls_million"] == 100 and r["chosen"]:
            text.append(f"| {r['pct']}% | {r['build']} | {100*r['regret_us']:.1f} | {r['other']} |")
    text.extend(["", "## Scope", "",
        "48 functional checks, 900 warmed runs and 200 connection tests each",
        "used a new cluster. The client timed 13,824,000 warmed calls and",
        "1,113,600 calls on 19,200 fresh connections. Calls in a block are",
        "dependent. The intervals resample complete order pairs within each",
        "history 2,500 times with the builds kept together. The histories are",
        "fixed and were chosen to distinguish these rules. Their frequencies",
        "on other systems are unknown.", "",
        "[All timings](tables/) · [SQL and Workbench records](runs.tar.gz)", ""])
    return "\n".join(text)
