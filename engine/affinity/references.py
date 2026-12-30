"""Reprice the very same live calls with three reference times."""
from argparse import ArgumentParser
from itertools import product
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from check_host import HERE, SETTINGS, get, mean, readback, require, save, series, w
from scatter import decomposition, packed
from measures import CASES, MIXES, ORDERS, indexed, match, summarize


def reprice(live,original,native,pool):
    require(all(isfinite(t) and t>0 for t in (live,original,native,pool)),"reference clocks")
    within,stock,rule = original-live,native-live,pool-live
    return dict(live=live,original=original,native=native,pool=pool,
                within=within,stock=stock,rule=rule,
                stock_shift=native-original,pool_shift=pool-original,
                stock_flip=int(stock*within<0),pool_flip=int(rule*within<0))


def observations(sample):
    estimates = summarize(sample)[0]
    for test,group,keys in (("placement","wide",("stock","rule")),
                            ("rotation","elapsed",("against_stock","against_pool"))):
        rows = getattr(sample,test)
        for mix in MIXES:
            def at(metric):
                return estimates[test,group,mix,metric]
            original = [r["elapsed"] for r in rows if r["build"]=="kfixed" and r["arm"]=="A"
                        and r["mode"]==mix and r.get("policy","wide")=="wide"]
            require(len(original)==len(CASES)*len(ORDERS)*(4 if test=="rotation" else 1),
                    "original statement count")
            v = reprice(at("kfixed"),mean(original),at("native"),at("kpool"))
            for metric,label in zip(("within","stock","rule"),("within",*keys),strict=True):
                match(v[metric],at(label))
            yield dict(test=test,mix=mix,**v)


def disagreement(rows):
    """Compare the two orders on the same histories at three and four readers."""
    layouts = ("three","wide")
    by = indexed([r for r in rows if r["policy"] in layouts],
                 ("policy","case","rep","mode","build","arm"),
                 (layouts,CASES,ORDERS,MIXES,w.BUILDS,"AB"))
    result = {}
    for key,b,arm,reference in (("pool_A","kpool","A","A"),("stock_A","native","A","A"),
                                ("pool_B","kpool","B","B"),("stock_B","native","B","B"),
                                ("within","kfixed","B","A")):
        for layout in layouts:
            def change(c,o):
                def saving(m):
                    return (by[layout,c,o,m,b,reference]["elapsed"]-
                            by[layout,c,o,m,"kfixed",arm]["elapsed"])
                return saving("packed")-saving("even")
            result[layout+"_"+key] = mean(abs(change(c,0)-change(c,1)) for c in CASES)
        result["increase_"+key] = result["wide_"+key]-result["three_"+key]
    return result


def report(source,destination):
    groups = {}
    rows,components = [],[]
    for setting in SETTINGS:
        base = source/setting.lower()
        by_schedule = []
        for sample in readback.series(base/"samples")[1:]:
            receipt = get(base/"windows"/(sample.name+".json"))
            require((receipt["setting"],receipt["round"])==(setting,sample.name)
                    and receipt["receipt"]==w.digest((base/"samples"/sample.name/"files.json").read_bytes()),
                    "wrong boot")
            rows.extend(dict(setting=setting,schedule=sample.name,**x) for x in observations(sample))
            by_schedule.append(disagreement(sample.placement))
            extra = packed(base/"samples"/sample.name)
            for part in decomposition(sample.placement,extra):
                if part["layout"] in ("three","wide"):
                    label = part["layout"]+"_pool_"+part["arm"]
                    match(part["scatter"],by_schedule[-1][label])
                components.append(dict(setting=setting,schedule=sample.name,**part))
        groups[setting] = {k:tuple(v[k] for v in by_schedule) for k in by_schedule[0]}
    for test,mix in product(("placement","rotation"),MIXES):
        block = [r for r in rows if (r["test"],r["mix"])==(test,mix)]
        require(len(block)==18 and {(r["setting"],r["schedule"]) for r in block}
                ==set(product(SETTINGS,w.ROUNDS[1:])),"missing comparison")
        print(test,mix,"opposite signs out of 18, stock and pool",
              sum(r["stock_flip"] for r in block),sum(r["pool_flip"] for r in block))
    destination.mkdir()
    save(destination/"references.csv",rows)
    save(destination/"readers.csv",list(series(groups)))
    require(len(components)==108,"time splits")
    save(destination/"components.csv",components)


if __name__=="__main__":
    require(__debug__,"run without -O")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,default=HERE)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.out:
        report(args.source,args.out)
    else:
        with TemporaryDirectory() as work:
            fresh = Path(work)/"comparisons"
            report(args.source,fresh)
            def files(folder):
                return {f.name:f.read_bytes() for f in folder.iterdir()}
            require(files(fresh)==files(HERE/fresh.name),"saved comparisons")
            print("Matched all 72 comparisons and the reader and timing tables.")
