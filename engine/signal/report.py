"""Recompute the decisions and the timing summary from the frozen Workbench receipts."""
import argparse
import json
from pathlib import Path
import audit
from trial import require
from paired import measure
from overhead import summarize

HERE=Path(__file__).parent.resolve()
COMP={"dev":["pulse","seen"],"refine":["guard"],"controls":["guard"],"hold":["guard","pulse"],
      "collision":["proxy","guard"],"reinsert":["guard","proxy"],"repair":["compact"],
      "fresh":["compact"],"confirm":["compact"],"stretch":["compact"]}


def lookup(rows,v):
    out={}
    for r in rows:
        if r["build"]==v:
            key=r["case"],r["arm"],r["rep"]
            require(key not in out,"duplicate observation")
            out[key]=r
    return out


def compare(rows,stage,v):
    refs={"confirm":["controls"],"stretch":["hold","collision"]}.get(stage,[stage])
    targets=lookup(rows[stage],v)
    control=lookup([r for k in refs for r in rows[k]],"project")
    require(targets.keys()==control.keys() and targets,"missing pair")
    result=[]
    for job in sorted(targets):
        a,b=control[job],targets[job]
        require(a["script_sha"]==b["script_sha"] and a["result"]==b["result"],job)
        prior=[measure(z["catalog"]["prior"]).b if "prior" in z["catalog"] else 0 for z in (a,b)]
        def item(key):
            x,y=[measure(z["plans"][key]) for z in (a,b)]
            return dict(project=x.b,candidate=y.b,delta=y.b-x.b,paths=[x.shape,y.shape],
                        costs=[z["plans"][key]["Plan"]["Total Cost"] for z in (a,b)])
        result.append(dict(case=job[0],arm=job[1],rep=job[2],prior=prior,hot=item("hot"),cold=item("cold")))
    return result


def score(items):
    diff=[i[k]["delta"] for i in items for k in ("hot","cold")]
    total=[sum(i["prior"][j]+i["hot"][name]+i["cold"][name] for i in items)
           for j,name in enumerate(("project","candidate"))]
    return dict(wins=sum(x<0 for x in diff), ties=diff.count(0),losses=sum(x>0 for x in diff),
                hot_wins=sum(i["hot"]["delta"]<0 for i in items),max_delta=max(diff),charged=total,
                sequence_losses=sum(i["prior"][1]-i["prior"][0]+i["hot"]["delta"]+i["cold"]["delta"]>0
                                    for i in items))


def prior_observation(r):
    ev=r["catalog"]["events"]
    traces=[e for e in ev if e.get("label")=="prior"]
    others=[e for e in ev if e.get("label")=="hot_force_u"]
    def get(group,k):
        return next(e for e in group if k in e)
    mark=get(traces,"leaves")
    return dict(case=r["case"],arm=r["arm"],rep=r["rep"],
                price=measure(r["catalog"]["prior"]).b,heap=get(traces,"heap")["heap"],
                later_heap=get(others,"heap")["heap"],later_skipped=get(others,"leaves")["skipped"],
                stats=next((x["bench"] for x in ev if "bench" in x),None),
                **{k:mark[k] for k in audit.run_signal.FIELDS})


def latency(rows):
    def one(r):
        first,second=[e["bench"] for e in r["catalog"]["events"]]
        a,b,c=second["passes"]
        return dict(plan=first["planning"],publish=a["mean_us"],clean=(b["mean_us"]+c["mean_us"])/2)
    ref=lookup(rows,"project")
    result={}
    for build in audit.STAGES["timing"][-1][1:]:
        cand=lookup(rows,build)
        require(cand.keys()==ref.keys(),"timing pairs")
        result[build]={k:summarize([(one(ref[t])[k],one(cand[t])[k]) for t in sorted(cand)])
                       for k in ("plan","publish","clean")}
    return result


def report(rows):
    results={}
    for stage,builds in COMP.items():
        for v in builds:
            pairs=compare(rows,stage,v)
            results[stage+"/"+v]=dict(summary=score(pairs),pairs=pairs)
    failures={}
    for v in ("pulse","seen","proxy","guard","compact"):
        failures[v]=[test for test,item in results.items() if test.endswith("/"+v)
                     and (item["summary"]["losses"] or item["summary"]["sequence_losses"])]
    def verified(v,stage,new):
        samples=[i for i in results[stage+"/"+v]["pairs"]
                 if i["case"]=="t002844" and i["arm"]=="pinned-before"]
        return bool(not failures[v] and len(samples)==2 and all(r["hot"]["delta"]<0 for r in samples)
                    and results[new+"/"+v]["summary"]["hot_wins"]>0)
    traces={s:[prior_observation(r) for r in rr if r["build"]=="trace"]
            for s,rr in rows.items() if any(r["build"]=="trace" for r in rr)}
    allrows=[r for rr in rows.values() for r in rr]
    plans=[p for r in allrows for p in list(r["plans"].values())+
           ([r["catalog"]["prior"]] if "prior" in r["catalog"] else [])]
    return dict(workloads=len(allrows),recorded_plans=len(plans),root_shared_reads=sum(
        p["Plan"].get("Shared Read Blocks",0) for p in plans),trace_plans=7*sum(map(len,traces.values())),
        failures=failures,guard_pass=verified("guard","refine","hold"),
        compact_pass=verified("compact","repair","fresh"), traces=traces,comparisons=results,
        timing=latency(rows["timing"]))


def render(data):
    out=["# Signal tests on PostgreSQL B-tree batches","",
         f'{data["workloads"]} Workbench loads and {data["recorded_plans"]} recorded plans. '
         f'{data["trace_plans"]} instrumented observations checked against the project build. '
         f'{data["root_shared_reads"]} root shared reads.',"",
         "## Decisions against project","",
         "A win means fewer root buffer hits plus reads on one automatic query. "
         "Each repeat counts once. The B totals include the prior lookup once where present. "
         "The last two rows reuse archived controls with identical SQL and the same project binary. "
         "Some cases recur in multiple stages. Compare only within a row.","",
         "| Stage / variant | Wins | Ties | Losses | Worst ΔB | Project B | Candidate B |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for name,item in data["comparisons"].items():
        s=item["summary"]
        out.append(f'| {name} | {s["wins"]} | {s["ties"]} | {s["losses"]} | {s["max_delta"]} | '
                   f'{s["charged"][0]} | {s["charged"][1]} |')
    out.extend(["",f'Guard passes all gates — {data["guard_pass"]}. '
                f'Compact passes all gates — {data["compact_pass"]}.',"",
                "## Direct observations of the earlier U lookup","",
                "In the collision stage the pending index count includes planning activity. "
                "Marked counts new line pointer hints. Covered counts TIDs represented by those hints. "
                "Later heap block visits use the diagnostic forced U after the two automatic probes on project. "
                "They depend on the preceding queries.","",
                "| Case | Arm | U blocks | Leaves | TIDs | Heap visits | Marked | Covered | Later heap |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|"])
    for z in sorted(data["traces"]["collision"],key=lambda z:(z["case"],z["arm"])):
        out.append(f'| {z["case"]} | {z["arm"]} | {z["stats"]["blocks"]} | {z["leaves"]} | '
                   f'{z["candidates"]} | {z["heap"]} | {z["marked"]} | {z["covered"]} | {z["later_heap"]} |')
    out+=["","## Workbench timing","",
          "Microseconds per call, 16 pairs of fresh clusters per comparison. "
          "Negative differences favor the candidate. Differences and percentages use paired medians. "
          "Intervals use median order statistics under an independence assumption. "
          "See the [protocol](timing-protocol.md) for what the timed loops include.","",
          "| Variant | Loop | Project | Candidate | Paired Δ | Median Δ % | 95% interval for Δ |",
          "|---|---|---:|---:|---:|---:|---:|"]
    for name,modes in data["timing"].items():
        for mode,s in modes.items():
            l,h=s["delta_ci95_us"]
            out.append(f'| {name} | {mode} | {s["before_us"]:.4f} | {s["after_us"]:.4f} | '
                       f'{s["delta_us"]:+.4f} | {s["change_pct"]:+.2f}% | [{l:+.4f}, {h:+.4f}] |')
    return "\n".join(out)+"\n"


def artifacts():
    r=report(audit.verify())
    return {"results.json":(json.dumps(r,sort_keys=True,indent=1)+"\n").encode(),
            "results.md":render(r).encode()}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write",action="store_true")
    args=cli.parse_args()
    outputs=artifacts()
    for k,b in outputs.items():
        if args.write:
            (HERE/k).write_bytes(b)
        require((HERE/k).read_bytes()==b,k)
    print(outputs["results.md"].decode())
