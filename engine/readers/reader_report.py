"""Write the four-reader report directly from the verified tables."""
import prepare as p
from reader_stats import TARGET


def render(_cases,means,effects,comparisons,diag):
    def effect(a,b):
        return next(r for r in effects if (r["baseline"],r["build"])==(a,b))

    def result(a,b,m):
        return next(r for r in comparisons if (r["baseline"],r["build"],r["mode"])==(a,b,m))

    def time(b,m):
        return next(r["on_us"] for r in means if r["build"]==b and r["mode"]==m)

    d = effect(*TARGET)
    even = result(*TARGET,"even")
    one = result(*TARGET,"one")
    text = ["# Which connection got key 7?", "",
        "Four readers made 240 calls each. I kept the number of calls on",
        "key 7 at 240 and changed who made them. The other 720 were on key 8.", "",
        "I measured the time to finish all 960 calls and divided by 960.",
        "The unit is µs per completed call. The timer includes the signals",
        "to start and finish, the choice of index and checking the replies.", "",
        "| Calls on key 7 | Original plan | Two thresholds | Saved |",
        "| --- | ---: | ---: | ---: |"]
    for r,label in ((even,"60 per reader"),(one,"240 on one reader")):
        text.append(f"| {label} | {r['base_us']:.3f} | {r['test_us']:.3f} | {r['saved_us']:+.3f} |")
    text.extend(["", "Both builds reuse batch memory. I subtracted the saving in the",
        "first row from the saving in the second row.", "",
        f"The difference was {d['d_us']:+.3f} µs per call, or {d['pct']:+.2f}% of the first",
        f"reference time. The paired 95% interval was {d['low']:+.2f}% to {d['high']:+.2f}%."])
    text.append({"one":"The [test](protocol.md) favoured a larger saving with one reader handling key 7.",
                 "even":"The [test](protocol.md) favoured a larger saving with key 7 spread evenly.",
                 "open":"The [test](protocol.md) left the order open."}[d["verdict"]])
    text.extend(["",f"The difference was positive on {d['larger_one']} of the 12 histories.",
        "Across the three separate pairs of orders the estimates ranged",
        f"from {d['smallest_pair_us']:+.3f} to {d['largest_pair_us']:+.3f} µs.", "",
        "## Time to finish the batch", "",
        "The centre columns keep the same total share of key 7. The outer",
        "columns give all the calls to one key.", "",
        "| Build | Only 8 | Even | One | Only 7 |",
        "| --- | ---: | ---: | ---: | ---: |"])
    for b in p.BUILDS:
        text.append(f"| {b} | "+" | ".join(f"{time(b,m):.3f}" for m in p.MODES)+" |")
    text.extend(["", "Native is unmodified PostgreSQL. The other four builds use batch",
        "reuse. kpool keeps the original plan. kfixed uses two thresholds,",
        "kplus uses the confidence table and klinear estimates time saved.", "",
        "| Secondary comparison | Difference, µs | Difference | Interval |",
        "| --- | ---: | ---: | ---: |"])
    for a,b in (("native","kfixed"),("kpool","kplus"),("kpool","klinear"),
                ("kfixed","kplus"),("kfixed","klinear")):
        r = effect(a,b)
        text.append(f"| {b} vs {a} | {r['d_us']:+.3f} | {r['pct']:+.2f}% | "
                    f"{r['low']:+.2f}% to {r['high']:+.2f}% |")
    text.extend(["", "A positive difference means that concentrating calls on key 7",
        "improved the test build's saving over its reference. Either build",
        "can still finish sooner when the calls are evenly distributed.", "",
        "## Would it cover training?", "",
        "I charged for the earlier Workbench training interval and fit once.",
        "These projections assume the measured rates over 100 million calls",
        "in batches like these. I excluded development, compilation and refits.",
        "Each saving compares with unmodified PostgreSQL.", "",
        "| Traffic | Build | Saving | Worst history | Setup, s | Net saved, s |",
        "| --- | --- | ---: | --- | ---: | ---: |"])
    for m in ("even","one"):
        for b in p.BUILDS[1:]:
            r = result("native",b,m)
            text.append(f"| {m} | {b} | {r['saving_pct']:+.2f}% | "
                f"{r['worst']} ({r['worst_pct']:+.2f}%) | {r['setup_s']:.3f} | "
                f"{r['net_100M_s']:+.1f} |")
    text.extend(["", "## Did the readers run together?", "",
        "For each block I recorded the time between the first and last",
        "reader starting, and the time when all four were inside their",
        "loops. The overlap divides the latter by the whole block.",
        "The last column counts blocks with no common interval. I kept",
        "those in the measurements too.", "",
        "| Traffic | Build | Start spread, µs | Overlap | No overlap |",
        "| --- | --- | ---: | ---: | ---: |"])
    for r in diag:
        if r["build"] in TARGET and r["mode"] in ("even","one"):
            text.append(f"| {r['mode']} | {r['build']} | {r['median_start_us']:.1f} | "
                        f"{r['median_overlap_pct']:.2f}% | {r['no_overlap']} / {r['blocks']} |")
    text.extend(["", "Those are medians across the B blocks. A and B run the same plan on",
        "native and kpool. Here are the within-cluster A minus B differences",
        "in µs per completed call, aggregated by history.", "",
        "| Build | Only 8 | Even | One | Only 7 |",
        "| --- | ---: | ---: | ---: | ---: |"])
    for b in ("native","kpool"):
        text.append(f"| {b} | "+" | ".join(f"{r['paired_us']:+.3f}"
                    for r in means if r["build"]==b)+" |")
    text.extend(["", "## Scope", "",
        "360 fresh clusters, 11,520 timed blocks and 11,059,200 calls.",
        "Ten more clusters repeated two earlier examples as checks.",
        "All readers used local sockets and warmed generic plans. One",
        "writer held its changes open. The next block waited for the",
        "slowest reader. Connection setup and preparation were outside",
        "the timer. The result describes this batch and this VM.", "",
        "I resampled three pairs of orders within each history 2,500 times.",
        "These twelve histories stay fixed. Only the comparison of kfixed",
        "with kpool was primary.", "",
        "[Histories](tables/cases.csv) · [Blocks](tables/blocks.csv) · "
        "[Comparisons](tables/comparisons.csv) · [Records](runs.tar.gz)", ""])
    return "\n".join(text)
