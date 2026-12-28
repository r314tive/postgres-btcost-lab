"""Online plan-cache decisions on the original freshkeys prefix statement.

No warm-up EXECUTEs. Each EXPLAIN ANALYZE executes the prepared statement
once. Its immediate neighbour is a metadata SELECT, not another EXPLAIN.
Timings include instrumentation and cache management. Use B separately.
"""
import sys
from collections import Counter, defaultdict
from statistics import median

if __package__:
    from . import triallab as t, freshkeys as f
else:
    import triallab as t, freshkeys as f

NAMES = ["base", "mixfast", "project"]
PREFIX = "cachetrial"
FIXTURES = ("s03", "s08", "s09", "s12")
MODES = ("auto", "force_custom_plan", "force_generic_plan")
KEYS = {"P": "peak", "R": "rare", "A": "absent"}
STARTS = ("PPPPP", "RRRRR", "AAAAA", "PPRRA", "ARRPP")


def schedule(first):
    # 7 of each argument per run. Positions 6..8 and 19..21 are identical.
    # The final two runs are permutations of the same first five arguments,
    # with a byte-identical continuation. The other three change exposure.
    rest = "".join(k * (5 - first.count(k)) for k in "PRA")
    return first + "PRA" + rest + "PRA"


def jobs():
    for tag, block, cfg in f.jobs():
        if tag[:3] in FIXTURES and tag.endswith("-skew-g"):
            i = FIXTURES.index(tag[:3])
            j = i % len(NAMES)
            order = NAMES[j:] + NAMES[:j]
            yield tag, dict(tag=tag, block=block, setting=cfg, order=order)


def snapshot(pos):
    # triallab.parse accepts an array with a single object holding 'Plan'.
    # Both the label and a typed flag distinguish counters from real plans.
    return (
        "SELECT json_build_array(json_build_object('metadata',true,'Plan',"
        "json_build_object('Node Type','Prepared statement counters',"
        f"'position',{pos},'name',name,'generic',generic_plans,'custom',custom_plans))) "
        "FROM pg_prepared_statements WHERE name='probe';"
    )


def render(p):
    cfg = p["setting"]
    assert cfg["profile"] == "skew" and cfg["rare"] == 1
    load, _ = f.render(cfg)
    n, peak = cfg["n"], cfg["peak_rows"]
    lines = [
        f"SET random_page_cost = {cfg['rpc']};",
        r"SELECT a AS k_peak FROM t WHERE id=1 \gset",
        rf"SELECT a AS k_rare FROM t WHERE id={n} \gset",
        # Verify the inputs once, independently of the prepared statement.
        rf"""SELECT 1 / ((count(*) FILTER (WHERE a=:'k_peak')={peak}
            AND count(*) FILTER (WHERE a=:'k_rare')=1
            AND count(*) FILTER (WHERE a='not-in-the-table')=0
            AND count(*) FILTER (WHERE id=1 AND a=:'k_peak')=1
            AND count(*) FILTER (WHERE id={n} AND a=:'k_rare')=1)::int)
            AS inputs_valid FROM t \gset""",
    ]
    args = {"P": ":'k_peak',1", "R": f":'k_rare',{n}", "A": f"'not-in-the-table',{n}"}
    labels = []
    for j, first in enumerate(STARTS):
        # Rotate mode order. Every history starts with a new plan source.
        r = (FIXTURES.index(p["tag"][:3]) + j) % len(MODES)
        for mode in MODES[r:] + MODES[:r]:
            lines += [f"SET plan_cache_mode = {mode};",
                      "PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;",
                      snapshot(0)]
            labels.append(["counters", mode, first, 0, None])
            for pos, k in enumerate(schedule(first), 1):
                lines.append("EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) "
                             f"EXECUTE probe({args[k]});")
                labels.append(["execution", mode, first, pos, KEYS[k]])
                lines.append(snapshot(pos))
                labels.append(["counters", mode, first, pos, KEYS[k]])
            lines.append("DEALLOCATE probe;")
    return load, "\n".join(lines) + "\n", labels


def _counts(meta, pos):
    assert meta["metadata"] is True
    m = meta["Plan"]
    assert m["name"] == "probe" and m["position"] == pos
    assert m["Node Type"] == "Prepared statement counters"
    pair = m["generic"], m["custom"]
    assert all(type(j) is int and j >= 0 for j in pair) and sum(pair) == pos
    return pair


def observations(x):
    """Yield one row per real execution, using counter deltas for classification."""
    for part in x["parts"]:
        data, labels = part["plans"], x["labels"]
        assert len(data) == len(labels)
        for i, (kind, mode, first, pos, key) in enumerate(labels):
            if kind == "counters":
                _counts(data[i], pos)
                continue
            assert kind == "execution" and key == KEYS[schedule(first)[pos - 1]]
            assert labels[i-1][:4] == ["counters", mode, first, pos-1]
            assert labels[i+1] == ["counters", mode, first, pos, key]
            previous, current = _counts(data[i-1], pos-1), _counts(data[i+1], pos)
            delta = (current[0] - previous[0], current[1] - previous[1])
            assert delta in ((0, 1), (1, 0)), (part["v"], mode, first, pos, delta)
            chosen = "generic" if delta[0] else "custom"
            if mode != "auto":
                assert mode == "force_" + chosen + "_plan"
            elif pos <= 5:
                assert chosen == "custom"
            doc = data[i]
            assert not doc.get("metadata") and doc["Plan"]["Actual Loops"] == 1
            path, b, rows = t.metric(doc)
            assert rows == int(key != "absent"), (mode, first, pos, key, rows)
            yield dict(tag=x["params"]["tag"], v=part["v"], mode=mode, start=first,
                       pos=pos, key=key, chosen=chosen, generic=current[0], custom=current[1],
                       path=path, b=b, cost=doc["Plan"]["Total Cost"],
                       planning_ms=doc["Planning Time"], execution_ms=doc["Execution Time"])


def summarize(x):
    groups = defaultdict(list)
    for obs in observations(x):
        groups[obs["v"], obs["mode"], obs["start"]].append(obs)
    assert len(groups) == len(NAMES) * len(MODES) * len(STARTS)
    result = {}
    for key, rows in groups.items():
        assert [r["pos"] for r in rows] == list(range(1, 22))
        assert Counter(r["key"] for r in rows) == dict.fromkeys(KEYS.values(), 7)
        result[key] = dict(
            B=sum(r["b"] for r in rows),
            first5_B=sum(r["b"] for r in rows[:5]),
            next3_B=sum(r["b"] for r in rows[5:8]),
            last3_B=sum(r["b"] for r in rows[-3:]),
            generic=rows[-1]["generic"], custom=rows[-1]["custom"],
            first_generic=next((r["pos"] for r in rows if r["chosen"] == "generic"), None),
            sequence="".join(r["chosen"][0] for r in rows),
            paths=dict(Counter(r["path"] for r in rows)),
            planning_ms=round(sum(r["planning_ms"] for r in rows), 6),
            execution_ms=round(sum(r["execution_ms"] for r in rows), 6))
    return result


def cases():
    for tag, x in t.cases(PREFIX, jobs, render):
        yield tag, x, summarize(x)


def audit():
    by_mode = defaultdict(list)
    for tag, x, data in cases():
        for (v, mode, first), z in data.items():
            by_mode[v, mode].append(z)
            if mode == "auto":
                print(tag, v, first, z["sequence"], "B", z["B"], "6..8", z["next3_B"],
                      "19..21", z["last3_B"], "custom/generic B",
                      data[v, MODES[1], first]["B"], data[v, MODES[2], first]["B"])
    for key, rows in sorted(by_mode.items()):
        print(*key, "histories", len(rows), "total B", sum(z["B"] for z in rows),
              "generic", sum(z["generic"] for z in rows),
              "custom", sum(z["custom"] for z in rows),
              "median history ms (EXPLAIN, planning/execution)",
              median(z["planning_ms"] for z in rows), median(z["execution_ms"] for z in rows))


if __name__ == "__main__":
    if "--guest" in sys.argv:
        t.guest(jobs, render)
    else:
        audit()
