"""Reproduce the two runs on the same virtual machine."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import readback
import host_report as report
import processor
import scatter
import workload as w
from estimate import columns,subtract,leave_one_out,mean,WEIGHTS,average,quantiles
from rebuild import save
from workload import require

HERE = w.HERE
MODES = ("default","poll")
GAP = ("placement","cross4","even","native")
SCATTER = ("placement","wide","difference","scatter_B")


def paired(k,default,poll):
    require(len(default)==len(poll)==6,"boot pairs")
    effect = subtract(default,poll)
    result = dict(test=k[0],group=k[1],mix=k[2],metric=k[3])
    for name,v in (("default",default),("poll",poll),("removed",effect)):
        result.update(columns(name,v))
    lo,hi = leave_one_out(effect)
    return dict(**result,omit_min=lo,omit_max=hi,positive=sum(v>0 for v in effect),
                **{f"pair{i}":x for i,x in enumerate(effect,1)})


def ratios(left,right):
    for k in (GAP,SCATTER,("placement","split1","even","native"),
              ("pgbench","select1","both","gap")):
        x,y = left[k],right[k]
        if min(x)>0:
            yield dict(test=k[0],group=k[1],mix=k[2],metric=k[3],
                       **columns("percent",subtract(x,y),x))


def relative(x,dx,y,dy):
    """Report a difference in percentage points with both denominators resampled."""
    require(len(x)==len(dx)==len(y)==len(dy)==6 and min(dx)>0 and min(dy)>0,"baselines")
    a,b = 100*mean(x)/mean(dx),100*mean(y)/mean(dy)
    def contrast(draw):
        return 100*(average(draw,x)/average(draw,dx)-average(draw,y)/average(draw,dy))
    lo,hi = quantiles([(contrast(draw),count) for draw,count in WEIGHTS])
    return dict(default_pct=a,poll_pct=b,difference_pp=a-b,lo_pp=lo,hi_pp=hi)


def normalized(left,right):
    for layout in w.POLICIES:
        base = ("placement",layout,"even","kpool")
        for field in ("scatter_B","scatter_A","change_B","change_A"):
            key = ("placement",layout,"difference",field)
            yield dict(layout=layout,measure=field,
                       **relative(left[key],left[base],right[key],right[base]))


def checks(data):
    for arm in "AB":
        def spread(layout):
            return data["placement",layout,"difference","scatter_"+arm]
        data["placement","four_minus_three","difference","scatter_"+arm] = subtract(
            spread("wide"),spread("three"))


def bindings(a,b):
    require(a[0].host["idle"]=="default" and b[0].host["idle"]=="poll","idle modes")
    require(a[0].host|{"idle":"poll"}==b[0].host,"other Linux settings changed")
    for x,y in zip(a,b):
        require(x.name==y.name and x.bins==y.bins and x.routes==y.routes,"changed programs or plans")
    prev = json.loads((w.ENGINE/"rules/repeat/tables/binaries.json").read_bytes())
    prev.update(json.loads((w.ENGINE/"price/tables/binaries.json").read_bytes()))
    require(all(a[0].bins[k]==prev[k] for k in w.SERVERS),"changed PostgreSQL binaries")


def analyze(src,dest):
    dest.mkdir()
    runs = [readback.series(src/mode/"samples") for mode in MODES]
    bindings(*runs)
    data,docs = [],[]
    for name,samples in zip(MODES,runs):
        v = report.outputs(samples,dest/name)
        terms,pairings = scatter.tables(src/name/"samples",samples,v)
        save(dest/name/"components.csv",terms)
        save(dest/name/"exchange.csv",pairings)
        records,counts = processor.collect(src/name/"windows",samples)
        docs.append(records)
        save(dest/name/"processor.csv",counts)
        v.update(processor.metrics(counts))
        checks(v)
        data.append(v)
    processor.chronology(*docs)
    left,right = data
    require(set(left)==set(right),"different metrics")
    comparisons = [paired(k,left[k],right[k]) for k in sorted(left)]
    save(dest/"pairs.csv",comparisons)
    save(dest/"percent_removed.csv",list(ratios(*data)))
    save(dest/"relative.csv",list(normalized(*data)))
    for k in (GAP,SCATTER):
        one = paired(k,left[k],right[k])
        print(k,"default %.3f, poll %.3f, difference %+.3f [%+.3f, %+.3f]" % (
            one["default"],one["poll"],one["removed"],one["removed_lo"],one["removed_hi"]))


def verify():
    with TemporaryDirectory() as work:
        tables = Path(work)/"tables"
        analyze(HERE,tables)
        saved = HERE/"tables"
        def files(root):
            return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}
        require(files(tables)==files(saved),"table names")
        for p in files(tables):
            require((tables/p).read_bytes()==(saved/p).read_bytes(),p)
        print("Matched both settings and all paired tables")


if __name__=="__main__":
    require(__debug__,"run without -O")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.out:
        analyze(args.source or HERE,args.out)
    else:
        require(not args.source,"use --out with --source")
        verify()
