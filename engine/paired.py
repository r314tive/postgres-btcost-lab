"""Offline 5 x 2 x 2 PostgreSQL plan audit. Standard library only, Python 3.9+.

Use analyze(iterable_of_rows), then render(result). B pairs always mean (cold, hot).
The reference below records outcomes, not assumed identities of new binaries.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction as F
import json
from pathlib import Path
import sys
from typing import NamedTuple

# Original 8 KiB released-analyze records. All four builds had the same
# forced U and V controls. U was the free path except for these overrides.
# Tuple fields: U cold, U hot, V cold, V hot, free path overrides.
REFERENCE = {
    "t002643": (3, 8, 5, 5, {"project": "S"}),
    "t002808": (3, 3, 5, 5, {"project": "V"}),
    "t002827": (4, 4, 5, 5, {"project": "V"}),
    "t002844": (3, 3, 5, 5, {"project": "V"}),
    "t002854": (4, 304, 5, 5, {"base": "V", "tail": "V", "project": "V"}),
}
CASES = tuple(REFERENCE)
GUARD = CASES[-1]
BUILDS = ("base", "v2", "tail", "project")
PA, PV, RA, RV = ARMS = ("pinned-analyze", "pinned-vacuum", "released-analyze", "released-vacuum")
SHORT = dict(zip(ARMS, ("PA", "PV", "RA", "RV")))
KEYS = ("cold", "hot")
QUERIES = tuple(k + s for s in ("", "_force_u", "_force_ver") for k in KEYS)
METRICS = ("project-v2", "project-base", "project-tail")
COUNTERS = tuple(f"{s} {op} Blocks" for s in ("Shared", "Local") for op in ("Hit", "Read"))


class Measure(NamedTuple):
    b: int
    shape: str


def reference(case, build, query):
    uc, uh, vc, vh, overrides = REFERENCE[case]
    path = (overrides.get(build, "U") if query in KEYS else
            "U" if query.endswith("_force_u") else "V")
    b = {"U": (uc, uh), "V": (vc, vh), "S": (9, 9)}[path][query.startswith("hot")]
    return Measure(b, ("B" if case == GUARD else "") + path)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def _tree(node):
    """Include child paths in shape. Never sum their buffer counters."""
    require(isinstance(node, dict) and isinstance(node.get("Node Type"), str), "missing Node Type")
    require(node.get("Index Name") is None or isinstance(node["Index Name"], str), "invalid index name")
    children = node.get("Plans", [])
    require(isinstance(children, list), "invalid Plans")
    return (node["Node Type"], node.get("Index Name"), tuple(_tree(c) for c in children))


SHAPES = {("Seq Scan", None, ()): "S"}
for _index, _path in (("acct_u", "U"), ("acct_ver", "V")):
    SHAPES["Index Scan", _index, ()] = _path
    SHAPES["Index Only Scan", _index, ()] = "O" + _path
    SHAPES["Bitmap Heap Scan", None, (("Bitmap Index Scan", _index, ()),)] = "B" + _path


def measure(doc):
    if isinstance(doc, list) and len(doc) == 1:
        doc = doc[0]
    require(isinstance(doc, dict) and isinstance(doc.get("Plan"), dict), "missing Plan")
    root = doc["Plan"]
    for field in ("Actual Rows", "Actual Loops"):
        require(type(root.get(field)) in (int, float) and root[field] == 1, field + " must be 1")
    counts = [root.get(k, 0) for k in COUNTERS]
    require(all(type(n) is int and n >= 0 for n in counts) and sum(counts) > 0, "invalid root buffers")
    shape = _tree(root)
    return Measure(sum(counts), SHAPES.get(shape, repr(shape)))


def _decode(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key " + key)
        result[key] = value
    return result


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as src:
        for i, line in enumerate(src, 1):
            if line.strip():
                try:
                    yield json.loads(line, object_pairs_hook=_decode)
                except ValueError as exc:
                    raise ValueError(f"{path}:{i} {exc}") from exc


def subtract(a, b):
    return a[0] - b[0], a[1] - b[1]


def mean(values):
    values = list(values)
    require(values, "no pairs")
    return tuple(F(sum(col), len(col)) for col in zip(*values))


def crossing(pair):
    """Hot fraction for a tie, including endpoints. A constant has no unique root."""
    c, h = pair
    if c == h or c*h > 0:
        return None
    return F(c, c-h)


def factorial(arms):
    """Four simple effects followed by release x cleanup difference-in-differences."""
    pa, pv, ra, rv = (arms[k] for k in ARMS)
    a, v = subtract(ra, pa), subtract(rv, pv)
    return a, v, subtract(pv, pa), subtract(rv, ra), subtract(v, a)


def _native(plans):
    return tuple(plans[k].b for k in KEYS)


def _classify(pair):
    c, h = pair
    if c == h == 0:
        return "equal"
    if c > 0 and h > 0:
        return "both_worse"
    if c*h < 0:
        return "trade"
    return "one_worse" if max(pair) > 0 else "better"


def analyze(rows):
    """Index by (case, arm, build, rep). All joins use rep, never file order."""
    data, forced, original, rounds = {}, [], [], set()
    samples = defaultdict(dict)
    controls = defaultdict(dict)
    for i, row in enumerate(rows, 1):
        require(isinstance(row, dict), f"row {i}: not an object")
        c, a, v, r = key = tuple(row.get(k) for k in ("case", "arm", "build", "rep"))
        require(c in CASES and a in ARMS and v in BUILDS and type(r) is int and r >= 0,
                f"row {i}: invalid identifiers {key!r}")
        require(key not in data, f"duplicate row {key}")
        raw = row.get("plans")
        require(isinstance(raw, dict) and set(raw) == set(QUERIES), f"{key}: expected six plans")
        plans = {}
        for query in QUERIES:
            try:
                obs = plans[query] = measure(raw[query])
            except ValueError as exc:
                raise ValueError(f"{key} {query}: {exc}") from exc
            if a == RA:
                want = reference(c, v, query)
                if obs != want:
                    original.append((key, query, want, obs))
        data[key] = plans
        rounds.add(r)
        samples[c, a, v][r] = _native(plans)
        valid = True
        for suffix, path in (("_force_u", "U"), ("_force_ver", "V")):
            for k in KEYS:
                q = k + suffix
                z = plans[q]
                if z.shape not in (path, "B"+path, "O"+path):
                    forced.append((key, q, z))
                    valid = False
                else:
                    controls[c, a, r, q][v] = z
        if valid:
            samples[c, a, "U-V:"+v][r] = tuple(
                plans[k+"_force_u"].b - plans[k+"_force_ver"].b for k in KEYS)
    require(data, "empty input")
    missing, unstable, repeated = [], [], 0
    for c in CASES:
        for a in ARMS:
            for v in BUILDS:
                present = samples[c, a, v]
                missing.extend((c, a, v, r) for r in sorted(rounds - present.keys()))
                if len(present) > 1:
                    repeated += 1
                    for q in QUERIES:
                        obs = {data[c, a, v, r][q] for r in present}
                        if len(obs) > 1:
                            unstable.append(((c, a, v), q, sorted(obs)))
            for other in BUILDS[:-1]:
                p, ref = samples[c, a, "project"], samples[c, a, other]
                for r in sorted(p.keys() & ref.keys()):
                    samples[c, a, "project-"+other][r] = subtract(p[r], ref[r])
    effects = {}
    for c in CASES:
        for metric in (*BUILDS, *METRICS, *("U-V:"+v for v in BUILDS)):
            by_arm = {a: samples[c, a, metric] for a in ARMS}
            common = set.intersection(*(set(xs) for xs in by_arm.values()))
            effects[c, metric] = {r: factorial({a: by_arm[a][r] for a in ARMS}) for r in sorted(common)}
    return dict(data=data, rounds=sorted(rounds), missing=missing, samples=dict(samples),
                effects=effects, original=sorted(original), forced=sorted(forced),
                repeated=repeated, unstable=unstable,
                drift=sorted((k, d) for k, d in controls.items() if len(set(d.values())) > 1))


def _fmt(x):
    return str(x.numerator) if isinstance(x, F) and x.denominator == 1 else str(x)


def _pair(p):
    return " / ".join(f"({_fmt(x)})" if F(x).denominator != 1 else _fmt(x) for x in p) if p is not None else "—"


def _threshold(pair):
    if pair is None:
        return "—"
    c, h = pair
    p = crossing(pair)
    if p is not None:
        return ("p > " if h < c else "p < ") + _fmt(p) if 0 < p < 1 else (
            "p > 0" if h < 0 else "p < 1" if c < 0 else f"never, tie at {_fmt(p)}")
    if c == h == 0:
        return "tie"
    return "all p" if max(pair) < 0 else "never"


def _describe(obs):
    return obs.shape.replace("|", "/") + "=" + str(obs.b)


def _short(key):
    c, a, v, r = key
    return f"{c} {SHORT[a]} {v} #{r}"


def _describe_paths(result, case, arm, build, reps):
    rows = result["data"]
    choices = sorted({"/".join(plans[k].shape for k in KEYS)
                      for (c, a, v, r), plans in rows.items()
                      if (c, a, v) == (case, arm, build) and r in reps})
    return ", ".join(choices).replace("|", "/") or "—"


def _priority(result):
    if result["missing"]:
        return f"Complete the matrix. The first missing record is {_short(result['missing'][0])}."
    if result["forced"]:
        key, q, z = result["forced"][0]
        return f"Check control {_short(key)} {q}. It returned {_describe(z)}."
    if result["unstable"]:
        key, q, obs = result["unstable"][0]
        return f"Repeat A/A for {' '.join(key)} {q}. B or the path changed between runs."
    if result["original"]:
        key, q, expected, actual = max(result["original"], key=lambda x: abs(x[2].b-x[3].b))
        return (f"Repeat {_short(key)} {q}. Expected {_describe(expected)}, "
                f"got {_describe(actual)}. Check the block size, binary, load and warm-up order.")
    if result["drift"]:
        c, a, r, q = result["drift"][0][0]
        return f"Compare copies and access methods for control {c} {SHORT[a]} #{r} {q}."
    first = ("Run A/A on independent loads of the same binary first. "
             if not result["repeated"] else "")
    items = [(sum(d), c, a, r, d) for (c, a, m), by_rep in result["samples"].items()
             if m == "project-v2" for r, d in by_rep.items() if min(d) > 0]
    if items:
        _, c, a, r, d = max(items)
        return first + (f"Check {c} {SHORT[a]} #{r}. Here project lost the most to v2 "
                f"across both keys ({_pair(d)}). Compare U−V, leaf counts, LP_DEAD and heap blocks "
                "on a separate copy. Keep the cheap lookup of key 7 on t002854 RA.")
    return first + "No double losses for project against v2. Check key 7 on t002854 RA."


def _source_report(out, result):
    total = sum(k[1] == RA for k in result["data"]) * len(QUERIES)
    diff = result["original"]
    out.extend(["## After release and ANALYZE", "",
                f"B and path shape matched on {total-len(diff)} of {total} available plans. "
                f"The full set has {120*len(result['rounds'])}. Shape includes node types and index names. "
                "Agreement on those fields cannot establish binary identity.", "",
                "| Build | Free plans matched | Forced plans matched |", "|---|---:|---:|"])
    for v in BUILDS:
        n = sum(key[1:3] == (RA, v) for key in result["data"])
        g = Counter(q in KEYS for key, q, _, _ in diff if key[2] == v)
        out.append(f"| {v} | {2*n-g[True]} of {2*n} | {4*n-g[False]} of {4*n} |")
    out.append("")
    if diff:
        for key, q, expected, actual in sorted(diff, key=lambda x: -abs(x[2].b-x[3].b))[:8]:
            out.append(f"- {_short(key)} {q} · expected {_describe(expected)}, observed {_describe(actual)}")
        out.append("")


def _diagnostics(out, result):
    out.extend(["## Repeats and controls", "",
                f"I repeated {result['repeated']} case and build combinations. "
                f"In {len(result['unstable'])} queries B or shape changed between runs. "
                "A/A also requires independent loads of the same binary.", "",
                f"{len(result['forced'])} forced plans missed the intended path. "
                "I exclude those from U−V and keep the free plans. "
                f"In {len(result['drift'])} forced controls, B or the path varied across builds. "
                "Dropping an index can change the scan type.", ""])
    for key, q, obs in result["unstable"][:4]:
        out.append(f"- {' '.join(key)} {q} · {', '.join(map(_describe, obs))}")
    for key, q, obs in result["forced"][:4]:
        out.append(f"- {_short(key)} {q} · {_describe(obs)}")
    for (c, a, r, q), by_v in result["drift"][:4]:
        desc = ", ".join(f"{v} {_describe(x)}" for v, x in sorted(by_v.items()))
        out.append(f"- {c} {SHORT[a]} #{r} {q} · {desc}")
    out.append("")


def _regressions(out, result):
    samples = result["samples"]
    out.extend(["## Where project lost", "",
                "Count one case and round with both builds. A loss means more accesses. "
                "A win saves accesses on at least one key without losing on the other.", "",
                "| Reference | Pairs | Both worse | One worse, one tied | Trade-off | Both tied | Win |",
                "|---|---:|---:|---:|---:|---:|---:|"])
    for m in METRICS:
        counts = Counter(_classify(p) for c in CASES for a in ARMS for p in samples[c, a, m].values())
        out.append(f"| {m[8:]} | {sum(counts.values())} | {counts['both_worse']} | "
                   f"{counts['one_worse']} | {counts['trade']} | {counts['equal']} | {counts['better']} |")
    out.extend(["", "PA and PV keep the transaction open. RA and RV release it before maintenance. "
                "A is ANALYZE and V is VACUUM with index cleanup and ANALYZE. "
                "In paths U means acct_u, V acct_ver and S a sequential scan. Prefix B means bitmap and O index only.", "",
                "Each case uses matched rounds. Δ is project − v2. "
                "U−V compares forced paths on project for the same rounds when both paths are verified. "
                "The last column gives the share p of requests for key 7 where project costs strictly less. "
                "Check the ranges below if the sign differs between runs.", "",
                "| Load | State | Pairs | v2 | project | v2 → project | Δ | U−V | Both worse | project wins |",
                "|---|---|---:|---:|---:|---|---:|---:|---:|---|"])
    for c in CASES:
        for a in ARMS:
            diff = samples[c, a, "project-v2"]
            if not diff:
                out.append(f"| {c} | {SHORT[a]} | 0 | — | — | — | — | — | — | — |")
                continue
            left, right = (mean(samples[c, a, v][r] for r in diff) for v in ("v2", "project"))
            delta = mean(diff.values())
            ctrl = samples[c, a, "U-V:project"]
            spread = mean(ctrl[r] for r in diff) if diff.keys() <= ctrl.keys() else None
            paths = " → ".join(_describe_paths(result, c, a, v, diff) for v in ("v2", "project"))
            losses = sum(min(pair) > 0 for pair in diff.values())
            out.append(f"| {c} | {SHORT[a]} | {len(diff)} | {_pair(left)} | {_pair(right)} | "
                       f"{paths} | {_pair(delta)} | {_pair(spread)} | {losses} | {_threshold(delta)} |")
    out.append("")
    for c in CASES:
        for a in ARMS:
            values = list(samples[c, a, "project-v2"].values())
            if len(set(values)) > 1:
                out.append(f"- {c} {SHORT[a]} · Δ by key ranges from "
                           f"{_pair(tuple(map(min, zip(*values))))} to {_pair(tuple(map(max, zip(*values))))}")
    out.append("")


def _factor_report(out, result):
    out.extend(["## Release and maintenance", "",
                "For each round, Δ compares the free plans on project and v2. "
                "U−V compares the two forced plans on project. Each entry averages paired differences "
                "over complete groups of four in a load and round. The last column is (RV−PV)−(RA−PA). "
                "It measures how VACUUM changes the effect of release.", "",
                "| Load | Y | Groups | RA−PA | RV−PV | PV−PA | RV−RA | Interaction |",
                "|---|---|---:|---:|---:|---:|---:|---:|"])
    for c in CASES:
        for m, label in (("project-v2", "Δ"), ("U-V:project", "U−V")):
            matched = result["effects"][c, m]
            avg = [mean(values) for values in zip(*matched.values())] if matched else [None]*5
            out.append(f"| {c} | {label} | {len(matched)} | " + " | ".join(map(_pair, avg)) + " |")
    out.extend(["", "The differences include the effects of warm-up. "
                "Repeated accesses count again. Elapsed time needs a separate test.", ""])


def _sensitivity(out, result):
    samples = result["samples"]
    out.extend(["## Query mix", "",
                "For p between 0 and 1 the expected difference is (1−p)·Δcold + p·Δhot. "
                "The loads have equal weight and a common share p. "
                "Each row uses only rounds available for all five loads. "
                "I picked these cases after seeing the original losses.", "",
                "| State | Rounds | All five, Δ | project wins | Without t002854, Δ | project wins |",
                "|---|---:|---:|---|---:|---|"])
    for a in ARMS:
        by_case = {c: samples[c, a, "project-v2"] for c in CASES}
        common = set.intersection(*(set(xs) for xs in by_case.values()))
        if not common:
            out.append(f"| {SHORT[a]} | 0 | — | — | — | — |")
            continue
        all_five, rest = (mean(by_case[c][r] for c in group for r in common)
                          for group in (CASES, CASES[:-1]))
        out.append(f"| {SHORT[a]} | {len(common)} | {_pair(all_five)} | {_threshold(all_five)} | "
                   f"{_pair(rest)} | {_threshold(rest)} |")
    out.append("")
    risk = samples[GUARD, RA, "project-v2"]
    if risk:
        d = mean(risk.values())
        out.extend([f"On t002854 RA alone Δ is {_pair(d)}. Project wins when "
                    f"{_threshold(d)}. The original break-even point was 1/300.", ""])



def gate(result, candidate):
    """Diagnostic B gate only. Apply to a full common set of repeats."""
    require(candidate in BUILDS[:-1], "expected base, v2 or tail")
    if result["missing"]:
        return None
    samples = result["samples"]
    reps = result["rounds"]
    fixed = []
    for c in CASES[:-1]:
        double = samples[c, RA, "project-v2"]
        delta = samples[c, RA, "project-"+candidate]
        if all(min(double[r]) > 0 and min(delta[r]) >= 0 and max(delta[r]) > 0 for r in reps):
            fixed.append(c)
    worse = sum(x < 0 for c in CASES for a in ARMS
                for d in samples[c, a, "project-"+candidate].values() for x in d)
    protected = [result["data"][GUARD, RA, candidate, r]["hot"] for r in reps]
    kept = all(z.b <= 5 and z.shape in ("V", "BV", "OV") for z in protected)
    return dict(fixed=fixed, worse=worse, kept=kept, passed=bool(fixed) and not worse and kept)


def _gate_report(out, result):
    out.extend(["## Alternatives to project", "",
                "For at least one of the first four RA loads, require a double loss for project "
                "against v2 and an improvement on at least one key in every round. "
                "Reject any loss against project on either key in any of the 20 cases. "
                "On t002854 RA also require acct_ver with B ≤ 5 for key 7.", ""])
    if result["missing"]:
        out.extend(["This check needs the complete matrix.", ""])
        return
    out.extend(["| Build | RA cases improved | Losses by key, round and case | Kept t002854 | B rule passed |",
                "|---|---:|---:|---|---|"])
    for build in BUILDS[:-1]:
        g = gate(result, build)
        out.append(f"| {build} | {len(g['fixed'])} | {g['worse']} | "
                   f"{'yes' if g['kept'] else 'no'} | {'yes' if g['passed'] else 'no'} |")
    out.extend(["", "This test covers the observed free plans. Check the horizon, result values, "
                "load order, planning time and client time separately before changing the formula. "
                "A new formula needs a fresh sample.", ""])

def render(result):
    n = len(result["data"])
    out = ["# Two keys in 20 PostgreSQL tests", "",
           f"Read {n} of {n+len(result['missing'])} possible records across the observed rounds "
           f"and checked {n*6} plans. Each pair shows **key 8 / key 7** (cold / hot). "
           "B counts shared and local buffer hits and reads at the plan root. "
           "Each root returned one row in one loop. EXPLAIN alone cannot verify the values.",
           "", "## First check", "", _priority(result), ""]
    _source_report(out, result)
    _diagnostics(out, result)
    _regressions(out, result)
    _factor_report(out, result)
    _sensitivity(out, result)
    _gate_report(out, result)
    return "\n".join(out).replace("\n\n\n", "\n\n")


def main(argv=None):
    cli = argparse.ArgumentParser(description="Paired audit of PostgreSQL 2 x 2 runs")
    cli.add_argument("file", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out is not None:
            require(args.file.resolve() != args.out.resolve(), "input and output must differ")
        report = render(analyze(read_jsonl(args.file)))
        if args.out is None:
            sys.stdout.buffer.write(report.encode("utf-8"))
        else:
            args.out.write_bytes(report.encode("utf-8"))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
