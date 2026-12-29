"""Recheck the jobs, server choices and guest CPU budgets without running Linux."""
from argparse import ArgumentParser
from collections import defaultdict
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import re

import loads as j
from loads import w,records,digest,machine,require
from estimate import mean
from rebuild import save


def block_rows(stage,r):
    for group in r["catalog"]["steps"]["place"]["groups"]:
        layout = j.POLICIES[group["code"]]
        for b in group["blocks"]:
            m,a,pair,hot,_,wall,_ = b[:7]
            rec = group["background"][pair]
            active = j.POSITIONS[rec["position"]]
            side = w.check_place.sides(b[7:]) if group["n"]==4 else {}
            yield dict(stage=stage,case=r["case"],rep=r["rep"],build=r["build"],layout=layout,
                       position=active,mode=("even","packed")[m],arm="AB"[a],pair=pair,hot=hot,
                       wall_ns=wall,**side)


def contribution(total_us,window,timed):
    # A single loop cannot run on two CPUs at once. Allow two microseconds
    # for the sum of user and system times returned in whole microseconds.
    require(0<timed<window and 0<total_us*1000<=window+2000,"loop times")
    low = max(0,total_us*1000-2000-(window-timed))
    high = min(timed,total_us*1000+2000)
    require(low<=high,"loop bounds")
    return low,high


def clocks(groups,build):
    for g in groups:
        layout = j.POLICIES[g["code"]]
        for i,bg in enumerate(g["background"]):
            timed = sum(b[5] for b in g["blocks"][i*4:i*4+4])
            win = bg["window_ns"]
            values = [child["total_us"] for child in bg["jobs"]]
            limits = [contribution(t,win,timed) for t in values]
            yield dict(build=build,layout=layout,position=j.POSITIONS[bg["position"]],
                       timed_ns=timed,window_ns=win,jobs=len(values),cpu_us=sum(values),
                       low_ns=sum(a for a,b in limits),high_ns=sum(b for a,b in limits),
                       active=sum(a>0 for a,b in limits))


def activity(stage,records):
    selected = defaultdict(list)
    for r in records:
        if r["layout"] in j.PINNED:
            selected[r["layout"],r["position"],r["build"]].append(r)
    require(len(selected)==60,"loop group count")
    for (layout,pos,build),items in sorted(selected.items()):
        require(len(items)==24,"two orders and twelve histories")
        calls = 4*960*len(items)
        def total(k):
            return sum(r[k] for r in items)
        jobs = total("jobs")
        require(jobs==(0 if pos=="off" else 48),"loop processes")
        yield dict(stage=stage,layout=layout,position=pos,build=build,calls=calls,
                   jobs=jobs,positive_floor=total("active"),total_us=total("cpu_us")/calls,
                   timed_min_us=total("low_ns")/(1000*calls),timed_max_us=total("high_ns")/(1000*calls),
                   window_us=total("window_ns")/(1000*calls),wall_us=total("timed_ns")/(1000*calls))


def setup(folder,stage):
    def get(f):
        return json.loads((folder/f).read_bytes())
    files = ("machine.json","binaries.json","runs.tar.gz","time.json")
    require({p.name for p in folder.iterdir()}==set(files)|{"files.json"},"file list")
    for p in folder.iterdir():
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<12*1024**2,"file")
    require(get("files.json")=={n:digest((folder/n).read_bytes()) for n in files},"file digest")
    main = w.HERE/"default/samples/check"
    host,bins,clock = (get(n) for n in ("machine.json","binaries.json","time.json"))
    machine.validate(host)
    require(host==json.loads((main/"machine.json").read_bytes()),"guest must match the default")
    require(clock["stage"]==stage and type(clock["elapsed_ns"]) is int,"clock")
    orig = json.loads((main/"binaries.json").read_bytes())
    ref = {"pgworkbench":orig["workbench"],"b8/inst/lib/libpq.so":orig["libpq"]}
    ref.update({"b8/variants/"+k+"/bin/postgres":orig[k] for k in j.BUILDS})
    require(set(bins)==set(ref)|{"lab/conf/place"} and
            all(bins[k]==v for k,v in ref.items()),"binaries")
    client = bins["lab/conf/place"]
    require(re.fullmatch("[0-9a-f]{64}",client) and client not in orig.values(),"client build")
    return host,bins,clock["elapsed_ns"]


def read(folder,stage,details=None):
    host,bins,elapsed = setup(folder,stage)
    sql = j.inputs(stage)
    small = stage=="jcheck"
    clusters = 6 if small else 72
    rows,wall,usage = [],[],[]
    with TemporaryDirectory() as work:
        root = Path(work)
        records.unpack(folder/"runs.tar.gz",root,sql,j.STAGES)
        routes = {}
        for r in j.suite().verify(root,sql,root/"audit"):
            if r["arm"]=="B":
                key = r["case"],r["build"]
                plan = routes.setdefault(key,r["paths"][0])
                require(r["paths"]==plan*r["n"],"plan changed")
        if not small:
            with (w.study.HERE/"tables/paths.csv").open(newline="",encoding="ascii") as f:
                require(routes=={(r["case"],r["build"]):r["key7_plan"]
                                 for r in csv.DictReader(f) if r["build"] in j.BUILDS},"earlier paths")
        for i in range(clusters):
            r = json.loads((root/"results"/stage/f"{i:04d}.json").read_bytes())
            require(r["binary_sha"]==bins["b8/variants/"+r["build"]+"/bin/postgres"]
                    and r["cli_sha"]==bins["pgworkbench"],"measured binaries")
            rows.extend(block_rows(stage,r))
            wall.append(r["wall_s"])
            usage.extend(clocks(r["catalog"]["steps"]["place"]["groups"],r["build"]))
    require(len(rows)==clusters*128,"block count")
    timed = sum(r["wall_ns"] for r in rows)
    require(len(usage)==clusters*32,"loop groups")
    def total(k):
        return sum(r[k] for r in usage)
    require(total("jobs")==clusters*30,"two loops in three positions on five groups")
    require(0<timed==total("timed_ns")<total("window_ns")<fsum(wall)*1e9<=elapsed+clusters*1000000,
            "stage time")
    require(0<total("low_ns")<=total("high_ns")<=2*timed,"activity")
    budget = dict(stage=stage,clusters=clusters,blocks=len(rows),calls=len(rows)*960,
                  driver_s=elapsed/1e9,clusters_s=fsum(wall),window_s=total("window_ns")/1e9,
                  timed_s=timed/1e9,jobs=total("jobs"),positive_floor=total("active"),
                  loop_cpu_s=total("cpu_us")/1e6,timed_min_s=total("low_ns")/1e9,
                  timed_max_s=total("high_ns")/1e9)
    if details is not None and not small:
        details.extend(activity(stage,usage))
    return host,bins,rows,budget


def cells(rows):
    by_key = defaultdict(dict)
    for r in rows:
        if r["layout"] not in j.PINNED:
            continue
        key = r["layout"],r["position"],r["mode"],r["build"],r["arm"]
        unit = r["case"],r["rep"]
        require(unit not in by_key[key],"duplicate cell")
        by_key[key][unit] = r
    require(len(by_key)==5*4*2*3*2,"missing cell")
    units = {(case,rep) for case in w.study.CASES for rep in (0,1)}
    require(all(set(v)==units for v in by_key.values()),"unbalanced histories")
    stage = rows[0]["stage"]
    for layout in j.PINNED:
        for pos in j.POSITIONS:
            for mode in ("even","packed"):
                def group(build,arm):
                    return by_key[layout,pos,mode,build,arm].values()
                def elapsed(build,arm="B"):
                    return mean(x["wall_ns"] for x in group(build,arm))/960000
                native,pool,live = (elapsed(b) for b in j.BUILDS)
                blocks = group("native","B")
                sides = {k:mean(x[k] for x in blocks) if layout in ("together","across","half") else None
                         for k in ("ab","cd","cd_last")}
                yield dict(stage=stage,layout=layout,position=pos,mode=mode,blocks=len(blocks),
                           native=native,kpool=pool,kfixed=live,
                           vs_native=native-live,vs_pool=pool-live,within=elapsed("kfixed","A")-live,
                           same_statement=elapsed("native","A")-native,
                           **sides)


def outcomes(groups):
    selected = {(r["layout"],r["position"]):r for r in groups if r["mode"]=="even"}
    require(len(selected)==20,"missing layout")
    def gap(a,b,pos):
        return selected[a,pos]["native"]-selected[b,pos]["native"]
    rows = {}
    for p in j.POSITIONS:
        for k,a,b in (("single","apart","one"),("half","half","together"),
                      ("across","across","together")):
            rows[k+"_"+p] = gap(a,b,p)
    rows["first"] = rows["single_spare"]-rows["single_AB"]
    rows["second"] = rows["half_AB"]-rows["half_CD"]
    rows["unused"] = rows["single_spare"]-rows["single_CD"]
    rows["symmetric"] = rows["across_AB"]-rows["across_CD"]
    return rows


def balance(rows):
    require(len(rows)==4*72*128,"need four complete boots")
    positions = defaultdict(list)
    for r in rows:
        if r["layout"] in j.PINNED:
            key = tuple(r[k] for k in ("case","build","rep","layout","mode","arm","position"))
            positions[key].append((r["pair"],r["hot"]))
    require(len(positions)==72*5*2*2*4,"expected every build and position")
    for k,data in positions.items():
        require(sorted(t[0] for t in data)==list(range(4)),"pair balance")
        if k[3] in ("together","half","across"):
            require(sorted(t[1] for t in data)==list(range(4)),"reader balance")


def verify(source,out):
    expected = list(j.STAGES)
    require({p.name for p in source.iterdir()}==set(expected),"boot list")
    all_cells,clocks,metrics,details = [],[],{},[]
    control = None
    part = []
    for stage in expected:
        host,bins,rows,budget = read(source/stage,stage,details)
        if control is None:
            control = host,bins
        require(control==(host,bins),"guest or binary changed")
        clocks.append(budget)
        if stage=="jcheck":
            continue
        observations = list(cells(rows))
        all_cells.extend(observations)
        metrics[stage] = outcomes(observations)
        part.extend(rows)
        if stage in ("j4","j8"):
            balance(part)
            part.clear()
    require(len(all_cells)==8*40 and not part,"complete boots")
    totals,summary = [],[]
    for label,rows in (("first_four",all_cells[:160]),("last_four",all_cells[160:]),("all",all_cells)):
        for i in range(40):
            group = rows[i::40]
            same = ("layout","position","mode","blocks")
            require(all(len({r[k] for r in group})==1 for k in same),"cell order")
            totals.append(dict(boots=label,layout=group[0]["layout"],position=group[0]["position"],
                               mode=group[0]["mode"],blocks=sum(r["blocks"] for r in group),
                               **{k:mean(r[k] for r in group) if group[0][k] is not None else None
                                  for k in group[0] if k not in (*same,"stage")}))
    for key in metrics["j1"]:
        series = {s:values[key] for s,values in metrics.items()}
        vals = list(series.values())
        summary.append(dict(metric=key,mean_us=mean(vals),first_four=mean(vals[:4]),last_four=mean(vals[4:]),
                            positive=sum(t>0 for t in vals),**series))
    out.mkdir()
    require(len(details)==480,"activity table")
    for name,data in (("boots",all_cells),("groups",totals),("gaps",summary),
                      ("budget",clocks),("loops",details)):
        save(out/(name+".csv"),data)
    for r in summary:
        if r["metric"] in ("first","second","unused","symmetric"):
            print(f"{r['metric']} {r['mean_us']:+.3f} µs, positive in {r['positive']}/8 boots")
    print("Verified 576 measured clusters, 70,778,880 calls and a separate pilot")


if __name__=="__main__":
    require(__debug__,"run without -O")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,default=j.HERE/"samples")
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.out:
        verify(args.source,args.out)
    else:
        with TemporaryDirectory() as d:
            new = Path(d)/"tables"
            verify(args.source,new)
            def data(path):
                return {p.name:p.read_bytes() for p in path.iterdir()}
            require(data(new)==data(j.HERE/"tables"),"saved tables")
