"""Make one report per Linux environment, retaining all six schedules."""
from argparse import ArgumentParser
from pathlib import Path
import json

import readback
import measures
import workload as w
from estimate import mean,columns
from rebuild import save
from workload import require
from machine import hints

PRICE = w.ENGINE/"confidence/tables/training-cost.json"
GROUPS = {
    "placement": ("placement","wide"),
    "price": ("rotation","elapsed"),
    "single": ("pgbench","select1"),
}


def collect(samples):
    require([s.name for s in samples]==list(w.ROUNDS),"controls and six schedules")
    records,orders,histories = [],[],[]
    for s in samples[1:]:
        obs,per_order,per_case = measures.summarize(s)
        records.append(obs)
        orders.extend(dict(round=s.name,**x) for x in per_order)
        histories.extend(dict(round=s.name,**x) for x in per_case)
    require(all(set(r)==set(records[0]) for r in records),"metric names")
    vectors = {k:tuple(r[k] for r in records) for k in sorted(records[0])}
    return vectors,orders,histories


def series_row(key,v):
    experiment,group,mix,metric = key
    return dict(test=experiment,group=group,mix=mix,metric=metric,**columns("value",v),
                **{f"r{i}":x for i,x in enumerate(v,1)})


def normalized(vectors):
    for group in w.POLICIES:
        def get(mix,metric):
            return vectors["placement",group,mix,metric]
        for mix in measures.MIXES:
            for field,base in (("rule","kpool"),("stock","native"),("table","native")):
                yield dict(layout=group,mix=mix,measure=field,baseline=base,
                           **columns("percent",get(mix,field),get(mix,base)))
        for arm in "AB":
            for key in ("change_"+arm,"scatter_"+arm):
                yield dict(layout=group,mix="difference",measure=key,baseline="even_kpool_B",
                           **columns("percent",get("difference",key),get("even","kpool")))


def training(vectors):
    fee = json.loads(PRICE.read_bytes())["total_s"]
    for layout in w.POLICIES:
        for mix in measures.MIXES:
            for rule,key,charge in (("kfixed","stock",0),("kplus","table",fee)):
                us = vectors["placement",layout,mix,key]
                net = [100*v-charge for v in us]
                yield dict(layout=layout,mix=mix,build=rule,charge_s=charge,
                           seconds_before=100*mean(us),**columns("seconds_after",net),
                           break_even_million=charge/mean(us) if charge and mean(us)>0 else None)


def outputs(samples,folder):
    vectors,orders,histories = collect(samples)
    folder.mkdir()
    save(folder/"estimates.csv",[series_row(k,v) for k,v in vectors.items()])
    save(folder/"orders.csv",orders)
    save(folder/"histories.csv",histories)
    save(folder/"percent.csv",list(normalized(vectors)))
    save(folder/"training.csv",list(training(vectors)))
    save(folder/"stages.csv",[c for s in samples for c in s.cost])
    save(folder/"paths.csv",[dict(case=c,**{b:samples[1].routes[c,b] for b in w.SERVERS})
                             for c in w.study.CASES])
    all_rotations = [r for s in samples[1:] for r in s.rotation]
    openings = list(w.check_rotate.price.openings(all_rotations,readers=(4,),repeats=48))
    save(folder/"decisions.csv",openings)
    return vectors


def selection():
    yield "Four readers, same CPUs",("placement","together","even","native")
    yield "Four readers, crossed",("placement","across","even","native")
    yield "Added time",("placement","cross4","even","native")
    yield "One reader, added time",("placement","split1","even","native")
    yield "SELECT 1, added time",(*GROUPS["single"],"both","gap")
    for mix in measures.MIXES:
        for key,label in (("native","Native"),("kfixed","Rule"),("stock","Saved against native"),
                          ("rule","Saved against allocator control")):
            yield label+", "+mix,(*GROUPS["placement"],mix,key)
        for key,label in (("cost","Cost over replay"),("control","Identical choice control"),
                          ("within","Saved on same connection")):
            yield label+", "+mix,(*GROUPS["price"],mix,key)
    for arm in "BA":
        for metric in ("change","scatter"):
            yield metric.capitalize()+" on "+arm,(*GROUPS["placement"],"difference",metric+"_"+arm)


def display(samples,vectors):
    h = samples[0].host
    print("Operator label",h["kind"],"VM or container hints",hints(h),"CPUs",h["cpus"])
    print("Microseconds per completed call, mean and 95% resampling interval")
    for label,key in selection():
        stats = columns("value",vectors[key])
        print(f'{label:<44} {stats["value"]:+8.3f}  {stats["value_lo"]:+8.3f} to {stats["value_hi"]:+8.3f}')


def compare(s,left,t,right):
    require(s[1].routes==t[1].routes,"plan mismatch")
    print("\nDifferent environments, no causal estimate. Times in microseconds per completed call.")
    for name,h in zip(("Left","Right"),(s[0],t[0])):
        print(name,h.host["kind"],h.host["kernel"],h.host["cpus"],h.host["idle"],hints(h.host))
    print("Different binary hashes",sorted(k for k in s[0].bins if s[0].bins[k]!=t[0].bins[k]))
    print(f'{"Measure":44} {"Left":>8} {"Right":>8}')
    for label,k in selection():
        print(f"{label:44} {mean(left[k]):+8.3f} {mean(right[k]):+8.3f}")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("samples",type=Path)
    cli.add_argument("--out",type=Path)
    cli.add_argument("--compare",type=Path,help="second samples directory")
    args = cli.parse_args()
    require(__debug__,"run without -O")
    samples = readback.series(args.samples)
    vectors = outputs(samples,args.out) if args.out else collect(samples)[0]
    display(samples,vectors)
    if args.out:
        from compare_page import write_local
        path = args.out/"local.html"
        write_local(path,samples[0].host["kind"],vectors)
        print("Open",path)
    if args.compare:
        others = readback.series(args.compare)
        compare(samples,vectors,others,collect(others)[0])
