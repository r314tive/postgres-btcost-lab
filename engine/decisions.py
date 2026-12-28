"""Replay decisions from matched Workbench receipts, even on a machine without PostgreSQL."""
import argparse
from itertools import accumulate
import json
from pathlib import Path

import cycle
import evidence
import horizon
import paired
import series
import witness
from trial import require, sha

TESTS = [
    ("bridge", "bridge", "matrix"), ("initial", "bridge", "initial"),
    ("prior7", "seen", "prior7"), ("prior8", "seen", "prior8"),
    ("newfirst", "bridge", "newfirst"), ("newfirst", "seen", "newfirst"),
    ("newsteady", "bridge", "newsteady"), ("newprior7", "seen", "newprior7"),
    ("newprior8", "seen", "newprior8"), ("horizon", "seen", "horizon"),
    ("cross", "seen", "cross")
]


def index(rows, name):
    out = {}
    for r in rows:
        if r["build"] == name:
            key = r["case"], r["arm"], r["rep"]
            require(key not in out, "duplicate pair")
            out[key] = r
    return out


def pairs(data, stage, build, base):
    a, b = index(data[base], "project"), index(data[stage], build)
    require(a and a.keys() == b.keys(), "missing comparison")
    result = []
    for key in sorted(a):
        l, r = a[key], b[key]
        for field in ("script_sha", "config_sha", "result", "workbench", "postgres", "cli_sha"):
            require(l[field] == r[field], field)
        prior = [paired.measure(x["catalog"]["prior"]).b if "prior" in x["catalog"] else 0
                 for x in (l, r)]
        items = []
        for label in ("hot", "cold"):
            left, right = [paired.measure(z["plans"][label]) for z in (l,r)]
            items.append(dict(key=label, before=left.b, after=right.b, delta=right.b-left.b,
                              paths=[left.shape,right.shape]))
        result.append(dict(case=key[0], arm=key[1], rep=key[2], prior=prior, items=items))
    return result


def score(rows):
    points = [p for r in rows for p in r["items"]]
    ds = [p["delta"] for p in points]
    prior = [sum(r["prior"][i] for r in rows) for i in range(2)]
    totals = [sum(p[name] for p in points) for name in ("before","after")]
    return dict(win=sum(d<0 for d in ds), tie=ds.count(0), loss=sum(d>0 for d in ds),
                min_delta=min(ds), max_delta=max(ds), prior=prior, probes=totals,
                including_prior=[p+t for p,t in zip(prior,totals)],
                path_changes=sum(p["paths"][0]!=p["paths"][1] for p in points))


def series_results(data):
    a, b = index(data["series"], "project"), index(data["series"], "bridge")
    require(a.keys()==b.keys() and len(a)==2*len(series.CASES), "series pairs")
    out = []
    def trace(r):
        return [paired.measure(x).b for x in [r["plans"]["hot"], *r["visits"]]]
    for key in sorted(a):
        case, arm, rep = key
        require(a[key]["script_sha"] == b[key]["script_sha"], key)
        x, y = trace(a[key]), trace(b[key])
        require(len(x)==len(y)==series.N, key)
        delta = list(accumulate(v-u for u,v in zip(x,y)))
        pred = [1-j if case=="t002827" else 14-2*j for j in range(series.N)]
        out.append(dict(case=case, rep=rep, project=x, bridge=y, predicted=pred, delta=delta,
                        matches=pred==delta,
                        first_tie=next((i for i,d in enumerate(delta,1) if d==0),None),
                        first_win=next((i for i,d in enumerate(delta,1) if d<0),None)))
    return out


def analyze(data):
    sections = {}
    for stage, build, base in TESTS:
        group = pairs(data, stage, build, base)
        sections[stage+"/"+build] = dict(pairs=group, score=score(group))
    bridge = cycle.decide(cycle.compare(data["bridge"],data["matrix"],"bridge","project"),
                          cycle.compare(data["initial"],data["initial"],"bridge","project"))
    decisions = {}
    for build in ("bridge","seen"):
        part = {k:v["score"] for k,v in sections.items() if k.endswith("/"+build)}
        bad = [k for k,s in part.items() if s["loss"] or s["including_prior"][1]>s["including_prior"][0]]
        decision = "reject" if bad or (build=="bridge" and not bridge["eligible"]) else (
            "no held-out improvement" if not any(s["win"] for k,s in part.items() if k.startswith("new"))
            else "needs independent replication")
        decisions[build] = dict(decision=decision, failing_comparisons=bad)
    rows = [r for stage in data.values() for r in stage]
    docs = [x for r in rows for x in [*r["plans"].values(), *r.get("visits",[]),
                                      *([r["catalog"]["prior"]] if "prior" in r["catalog"] else [])]]
    return dict(workloads=len(rows), plans=len(docs),
                shared_reads=sum(p["Plan"].get("Shared Read Blocks",0) for p in docs),
                original_bridge_gate=bridge, decisions=decisions,
                comparisons=sections, series=series_results(data))


def worst(section):
    candidates = [(p["delta"],r["case"],r["arm"],p["key"],p["before"],p["after"])
                  for r in section["pairs"] for p in r["items"] if p["delta"]>0]
    return min(candidates, key=lambda x:(-x[0],x[1:])) if candidates else None


def render(result):
    lines = ["# Paired decisions", "",
        f'{result["workloads"]} fresh clusters, {result["plans"]} recorded plans, '
        f'{result["shared_reads"]} root shared reads. Each plan is counted once.', ""]
    for build, item in result["decisions"].items():
        lines.append(f'- **{build}** — {item["decision"]}. Failing comparisons — '
                     + (", ".join(item["failing_comparisons"]) or "none") + ".")
    lines += ["", "## Automatic paths against project", "",
              "Each key and repeat contributes one observation. Lower B wins. Totals are project → candidate. "
              "Both totals include both keys. The last column also charges each recorded prior once. "
              "Suppressed warm-ups and later forced paths are excluded. Compare only within a row.", "",
              "| Stage / candidate | Win | Tie | Loss | Changed paths | ΔB range | Probe B | With prior B |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    def fmt(a):
        return f"{a[0]} → {a[1]}"
    for name,item in result["comparisons"].items():
        s = item["score"]
        lines.append(f'| {name} | {s["win"]} | {s["tie"]} | {s["loss"]} | {s["path_changes"]} | '
                     f'{s["min_delta"]}…{s["max_delta"]} | {fmt(s["probes"])} | {fmt(s["including_prior"])} |')
    lines += ["", "## Prefix test on key 7", "",
              "A tie or win refers to cumulative B, including the first execution. "
              "The prediction must match all 16 prefixes in both rounds for a case to pass.", "",
              "| Case | Round | First tie | First strict win | ΔB at 16 | All prefixes match |",
              "|---|---:|---:|---:|---:|---|"]
    for r in result["series"]:
        lines.append(f'| {r["case"]} | {r["rep"]+1} | {r["first_tie"] or "—"} | '
                     f'{r["first_win"] or "—"} | {r["delta"][-1]} | {r["matches"]} |')
    lines += ["", "## Changed automatic paths or counts", "",
              "Hot denotes key 7. Cold denotes key 8 and runs second. U uses acct_u, V uses acct_ver, "
              "S is sequential, B before a letter means bitmap. Each entry gives the root B and path.", "",
              "| Test | Case | Arm | Round | Prior B | Hot | Cold |",
              "|---|---|---|---:|---:|---|---|"]
    for name,group in result["comparisons"].items():
        for row in group["pairs"]:
            if (not name.startswith(("horizon/","cross/")) and
                    all(not p["delta"] and len(set(p["paths"]))==1 for p in row["items"])):
                continue
            def entry(p):
                return fmt([str(p["before"])+p["paths"][0],str(p["after"])+p["paths"][1]])
            lines.append(f'| {name} | {row["case"]} | {row["arm"]} | {row["rep"]+1} | '
                         f'{fmt(row["prior"])} | '+ " | ".join(map(entry,row["items"]))+" |")
    lines += ["", "## Standalone SQL prefixes", "",
              "For each listed comparison the engine selects the largest positive ΔB with deterministic "
              "tie-breaking. Run each file against each build in its own empty disposable cluster only. "
              "These prefixes preserve the history through the offending key and omit later controls.", ""]
    for name,w in result["witnesses"].items():
        lines.append(f'- [{name}]({w["file"]}) — {w["case"]}, {w["arm"]}, {w["key"]}, '
                     f'{w["before"]} → {w["after"]} B.')
    return "\n".join(lines)+"\n"


def artifacts(directory):
    require((directory/"SHA256SUMS").read_bytes()==evidence.checksums(directory).encode(), "checksums")
    data = evidence.verify(directory)
    require(set(data)==set(evidence.BASE)|set(evidence.freeze.STAGES)|{"series","horizon","cross"}, "stage set")
    result = analyze(data)
    result["witnesses"] = {}
    files = {}
    for name in ("initial/bridge","newfirst/bridge","newfirst/seen","newprior7/seen",
                 "newprior8/seen","horizon/seen","cross/seen"):
        choice = worst(result["comparisons"][name])
        if not choice:
            continue
        _, case, arm, key, before, after = choice
        stage, build = name.split("/")
        source = evidence.check_source(stage,directory)[2][case+"-"+arm+".sql"]
        file = f"witnesses/{stage}-{build}-{case}-{key}.sql"
        files[file] = witness.extract(source,key)
        result["witnesses"][name] = dict(file=file,sha256=sha(files[file]),case=case,
                                        arm=arm,key=key,before=before,after=after)
    files["results.md"] = render(result).encode()
    files["results.json"] = (json.dumps(result, indent=1, sort_keys=True)+"\n").encode()
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dir", type=Path, default=evidence.SAVED)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    outputs = artifacts(args.dir)
    for name,blob in outputs.items():
        dest = args.dir.parent/name
        if args.write:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(blob)
        require(dest.read_bytes()==blob, "differs from replay: "+name)
    print(outputs["results.md"].decode().split("## Changed")[0])
