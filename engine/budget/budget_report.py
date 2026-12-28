"""Recompute the cost of each executed query and each charged sequence."""
import json
from pathlib import Path
import sys
import verify as v
from verify import measure,require,probes,previous

def summary(r):
    c=r["catalog"]
    before=previous(r)
    p=probes(r)
    steps=c["steps"]
    return dict(prior=measure(before).b if before else 0,
        probes={k:dict(b=measure(doc).b,path=measure(doc).shape,cost=doc["Plan"]["Total Cost"])
                for k,doc in p.items()},
        generations=[g[0] for g in c["generations"][:len(p)]],
        states=[steps[k] for k in ("priorstate","readstate") if k in steps])

def compare(a,b):
    require((a["source_sha"],a["result"],a["cli_sha"])==(b["source_sha"],b["result"],b["cli_sha"]),"control mismatch")
    left,right=summary(a),summary(b)
    require(list(left["probes"])==list(right["probes"]),"different observation order")
    def series(s):
        return [s["prior"]]+[d["b"] for d in s["probes"].values()]
    x,y=series(left),series(right)
    delta=[d-c for c,d in zip(x[1:],y[1:])]
    return dict(case=a["case"],arm=a["arm"],rep=a["rep"],order=list(left["probes"]),
        project=left,variant=right,delta=delta,total=[sum(x),sum(y)])

def byvariant(rows,k):
    obj={(r["case"],r["arm"],r["rep"]):r for r in rows if r["build"]==k}
    require(len(obj)==sum(r["build"]==k for r in rows),"duplicate pair")
    return obj

def wtl(seq):
    return [sum(x<0 for x in seq),sum(x==0 for x in seq),sum(x>0 for x in seq)]

def calculate(stages):
    tables={}
    exact=[]
    identical=0
    probes_checked=0
    roots=reads=0
    for stage,rows in stages.items():
        for r in rows:
            docs=[*r["plans"].values()]+[p for k,p in probes(r).items() if k not in v.READERS]
            if previous(r):docs.append(previous(r))
            roots+=len(docs)
            reads+=sum(doc["Plan"]["Shared Read Blocks"] for doc in docs)
        base=byvariant(stages["classic"] if stage=="bridge" else rows,"project")
        lookup={k:byvariant(rows,k) for k in v.SCENARIOS[stage][3].split()}
        for name,data in lookup.items():
            if name=="project":continue
            require(data.keys()==base.keys(),stage)
            tests=[compare(base[j],data[j]) for j in sorted(base)]
            individual=[z for t in tests for z in t["delta"]]
            joint=[t["total"][1]-t["total"][0] for t in tests]
            clean=all(max(t["delta"])<=0 and t["total"][1]<=t["total"][0] for t in tests)
            tables[stage+"/"+name]=dict(bytes=v.SIZES[name],individual=wtl(individual),sequence=wtl(joint),
                worst=max(individual),max_sequence=max(joint),charged=[sum(t["total"][i] for t in tests) for i in [0,1]],
                strict=clean and min(individual)<0,cases=tests)
        if "ten" in lookup and "compact" in lookup:
            for j in sorted(lookup["ten"]):
                a,b=(lookup[k][j] for k in ("compact","ten"))
                p=compare(a,b)
                keys=("prior","probes","generations")
                differences=[key for key in keys if p["project"][key]!=p["variant"][key]]
                if differences:
                    exact.append([stage,*j,differences])
                else:
                    identical+=1
                probes_checked+=len(p["order"])
    return dict(loads=sum(map(len,stages.values())),plans=roots,shared_reads=reads,
        exactly_matching_sequences=identical,compared_probes=probes_checked,disagreements=exact,comparisons=tables)

def render(result):
    msg=["# Workbench results for the B-tree feedback budget","",
      f"{result['loads']} completed cluster runs, {result['plans']} recorded plan roots and {result['shared_reads']} shared block reads at the roots.",
      "",f"Ten vs compact matched on {result['exactly_matching_sequences']} sequences. Compared {result['compared_probes']} automatic executions. Disagreements in prior B, path, cost, B or plan generation occurred in {len(result['disagreements'])} sequences.",
      "","All rows compare with project. Bridge uses the identical SQL and the project run from classic. B counts root buffer hits plus reads. W, T and L count lower, equal and higher B. The sequence includes the prior once. Separate rows share fixtures, so compare only within a row.",
      "","| Stage / variant | Bytes | Query W / T / L | Max ΔB | Sequence W / T / L | Max ΔB | B project → variant |",
      "|---|---:|---:|---:|---:|---:|---:|"]
    def fmt(x):return " / ".join(map(str,x))
    for k,item in result["comparisons"].items():
        msg.append(f"| {k} | {item['bytes']} | {fmt(item['individual'])} | {item['worst']:+} | {fmt(item['sequence'])} | {item['max_sequence']:+} | {item['charged'][0]} → {item['charged'][1]} |")
    msg.extend(["","## Selected paired executions","","First round. Each vector starts with the paid prior, followed by the named automatic probes. G is the generic plan generation per automatic execution for the tested variant. Controls after the writer finished are excluded.","",
        "| Stage / variant | Case | Arm | Automatic probes | Project B | Variant B | G |",
        "|---|---|---|---|---|---|---|"])
    keep={"duel/compact","gate/extent","gate/lease","stress/ten","stress/three","stress/six","stress/tiny",
          "repair/holdten","repair/early","repair/earlyoid"}
    for k,item in result["comparisons"].items():
        if k not in keep:continue
        for t in item["cases"]:
            if t["rep"]!=0:continue
            if t["case"] not in ("live","repeat","unrelated","committed","same","off","refreshed","stale759","stale1133","low","medium","high","t002844","quiet"):continue
            if t["case"]=="committed" and t["arm"]!="pinned-reuse":continue
            def values(a):
                return fmt([a["prior"]]+[a["probes"][z]["b"] for z in t["order"]])
            msg.append(f"| {k} | {t['case']} | {t['arm']} | {fmt(t['order'])} | {values(t['project'])} | {values(t['variant'])} | {fmt(t['variant']['generations'])} |")
    return "\n".join(msg)+"\n"

def output(data,dest,write):
    md=render(data).encode()
    raw=(json.dumps(data,sort_keys=True,separators=(",",":"))+"\n").encode()
    for name,blob in (("results.md",md),("results.json",raw)):
        f=dest/name
        if write:f.write_bytes(blob)
        require(f.read_bytes()==blob,name+" differs from recomputation")
    print(md.decode().split("## Selected")[0])

if __name__=="__main__":
    output(calculate(v.verify()),Path(__file__).parent,"--write" in sys.argv)
