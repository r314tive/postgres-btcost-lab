"""Recompute the Windows affinity comparison from the guest records and host counters."""
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

from labels import ORDERS,SETTINGS,check_points,expected,require
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"hosts"))
import workload as w
import readback
import host_report
import processor
from estimate import columns,subtract,mean
from rebuild import save


def get(p):
    return json.loads(p.read_bytes())


def check_host(path,setting,run,doc,counts):
    name = run.name
    require(doc["setting"]==setting and doc["receipt"]==w.digest((path/"files.json").read_bytes()),
            "host receipt")
    source = w.HERE/"default/samples/check"
    require(run.host==get(source/"machine.json"),"same guest")
    require(run.bins==get(source/"binaries.json"),"same ten programs")
    points = doc["points"]
    check_points(points,setting,name)
    phases = {x["phase"]:x for x in counts if x["round"]==name}
    require(len(phases)==5,"driver count")
    for pos,phase in ((3,"placement"),(5,"rotation"),(7,"pgbench")):
        a,b = points[pos:pos+2]
        elapsed = (b["at_ns"]-a["at_ns"])/1e9
        row = phases[phase]
        require(abs(elapsed-row["wall_s"])<.2,"stage clocks")
        times = [(y-x)*1e-7 for x,y in zip(a["threads_100ns"],b["threads_100ns"],strict=True)]
        require(0<sum(times)<=row["qemu_s"]+.3,"process and thread clocks")
        row["vcpus_s"] = sum(times)
        for i,v in enumerate(times):
            row[f"vcpu_{i}_s"] = v


def chronology(all_docs):
    rows = []
    for i,order in enumerate((SETTINGS,*ORDERS)):
        for setting in order:
            d = all_docs[setting][i]
            require((d["setting"],d["round"])==(setting,w.ROUNDS[i]),"boot sequence")
            rows.append(d)
    require(len({d["receipt"] for d in rows})==21,"a run was used twice")
    for x,y in zip(rows,rows[1:]):
        a,b = x["samples"][-1],y["samples"][0]
        require(a["monotonic_ns"]<b["monotonic_ns"] and
                datetime.fromisoformat(a["utc"])<datetime.fromisoformat(b["utc"]),"boot order")


def scatter(rows,base,arm):
    values = {}
    for r in rows:
        if r["policy"]=="wide" and r["arm"]==arm and r["build"] in (base,"kfixed"):
            key = r["case"],r["rep"],r["mode"],r["build"]
            require(key not in values,"duplicate measurement")
            values[key] = r["elapsed"]
    require(len(values)==12*2*2*2,"four-reader mix")
    def contrast(c,i):
        def gain(m):
            return values[c,i,m,base]-values[c,i,m,"kfixed"]
        return gain("packed")-gain("even")
    return mean(abs(contrast(c,0)-contrast(c,1)) for c in w.study.CASES)


def select(runs,counts):
    vectors = host_report.collect(runs)[0]
    vectors.update(processor.metrics(counts))
    out = {}
    def take(name,*keys):
        out[name] = vectors[keys]
    for layout in ("wide","three"):
        for arm in "AB":
            for metric in ("scatter","change"):
                label = metric+"_"+arm
                take(layout+"_"+label,"placement",layout,"difference",label)
    for arm in "AB":
        for base in ("kpool","native"):
            v = tuple(scatter(s.placement,base,arm) for s in runs[1:])
            if base=="kpool":
                require(v==out["wide_scatter_"+arm],"scatter check")
            else:
                out["native_scatter_"+arm] = v
    for layout in ("one","apart","split1","together","across","cross4"):
        take(layout,"placement",layout,"even","native")
    for key in ("same","other","gap"):
        take("pgbench_"+key,"pgbench","select1","both",key)
    for mix in ("even","packed"):
        for key in ("native","kpool","kfixed","stock","rule","control","within",
                    "native_migrations","native_together_before","native_together_after",
                    "native_backend_wait","native_client_wait"):
            take(mix+"_"+key,"placement","wide",mix,key)
        for key in ("gross","cost","control","net","within"):
            take(mix+"_rotation_"+key,"rotation","elapsed",mix,key)
    for phase in ("off","idle","both"):
        for key in (("wall_s","qemu_s") if phase=="both" else ("nonidle_cpus","qemu_cpus")):
            take(phase+"_"+key,"windows",phase,"all",key)
    return out


def series(data):
    keys = list(data["Any"])
    require(all(list(data[k])==keys for k in SETTINGS),"metric list")
    for metric in keys:
        v = {k:data[k][metric] for k in SETTINGS}
        for a,b in (("Set","Pin"),("Any","Pin"),("Any","Set")):
            v[a+"-"+b] = subtract(v[a],v[b])
        for setting,x in v.items():
            require(len(x)==6,"six schedules")
            yield dict(metric=metric,setting=setting,**columns("value",x),
                       positive=sum(y>0 for y in x),**{f"r{i}":y for i,y in enumerate(x,1)})


def normalized(data):
    for setting,d in data.items():
        for key,base in (("wide_scatter_B","even_kpool"),("wide_scatter_A","even_kpool"),
                         ("even_stock","even_native"),("packed_stock","packed_native"),
                         ("even_rule","even_kpool"),("packed_rule","packed_kpool")):
            yield dict(setting=setting,measure=key,baseline=base,**columns("percent",d[key],d[base]))


def report(source,out):
    info = get(source/"image.json")
    require(info["layout"]==expected(),"Windows topology")
    require(info["host_code"]=={n:w.digest((HERE/n).read_bytes())
                                  for n in ("labels.py","win_threads.py","plan.md")},"host source")
    require(info["guest"]["source"]=={n:w.digest((w.HERE/n).read_bytes())
                                        for n in ("workload.py","machine.py","run.py")},"guest source")
    docs,data,windows,stages = {},{},[],[]
    prior = None
    for setting in SETTINGS:
        base = source/setting.lower()
        runs = readback.series(base/"samples")
        routes = [s.routes for s in runs]
        if prior is not None:
            require(prior==routes,"different plans")
        prior = routes
        documents,counts = processor.collect(base/"windows",runs)
        for s,d in zip(runs,documents,strict=True):
            check_host(base/"samples"/s.name,setting,s,d,counts)
            stages.extend(dict(setting=setting,**r) for r in s.cost)
        docs[setting] = documents
        data[setting] = select(runs,counts)
        for row in counts:
            for key in ["vcpus_s",*(f"vcpu_{i}_s" for i in range(6))]:
                row.setdefault(key,None)
            windows.append(dict(setting=setting,**row))
        print(setting,"matched the controls, six schedules, CPU masks and clocks",flush=True)
    chronology(docs)
    out.mkdir()
    results = list(series(data))
    for name,rows in (("estimates",results),("percent",list(normalized(data))),
                      ("processor",windows),("stages",stages)):
        save(out/(name+".csv"),rows)
    for r in results:
        if (r["metric"],r["setting"]) in (("wide_scatter_B","Set-Pin"),("cross4","Pin")):
            print(r["metric"],r["setting"],"%+.3f [%+.3f, %+.3f], positive in %d/6" %
                  (r["value"],r["value_lo"],r["value_hi"],r["positive"]))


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
            fresh = Path(work)/"tables"
            report(args.source,fresh)
            def files(folder):
                return {p.name:p.read_bytes() for p in folder.iterdir()}
            require(files(fresh)==files(HERE/"tables"),"saved results")
            print("Matched all four tables.")
