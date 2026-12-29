"""Bind each trace window to the checked, timed block in its Workbench receipt."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json

import capture as c
import events
import window_time
import machine
from capture import w,records,require
from estimate import mean
from rebuild import save


def blocks(root,stage,seq):
    for i,job in enumerate(seq["queue"]):
        path = root/"results"/stage/f"{i:04d}.json"
        data = json.loads(path.read_bytes())["catalog"]["steps"]["place"]
        for group in data["groups"]:
            if c.POLICIES[group["code"]] in c.GROUPS:
                block, = (b for b in group["blocks"] if b[:3]==[0,1,2])
                yield job,data["rank"],group,block


def unpack(folder,stage):
    sql = c.frozen(stage)
    with TemporaryDirectory() as work:
        root = Path(work)
        records.unpack(folder/"runs.tar.gz",root,sql,c.STAGES)
        rows = list(c.suite().verify(root,sql,root/"audit"))
        require(len(rows)==128,"four clusters")
        meta = records.queue(root,sql[stage],stage,c.STAGES)
        return list(blocks(root,stage,meta))


def validate(meta,index,code,rank,wall):
    require((meta["index"],meta["code"],meta["rank"])==(index,code,rank),"window order")
    require(meta["end_ns"]-meta["start_ns"]==wall,"elapsed time mismatch")
    stats = meta["buffers"]
    require(set(stats)=={f"cpu{i}" for i in range(6)},"buffers")
    for v in stats.values():
        require(v["entries"]>=0 and v["overrun"]==v["commit overrun"]==v["dropped events"]==0,
                "trace loss")


def read(folder,stage):
    def load(stem):
        return json.loads((folder/(stem+".json")).read_bytes())
    host = load("machine")
    machine.validate(host)
    require(host["kind"]=="guest" and host["hypervisor"] and host["cpus"]==list(range(6)),"host")
    timers = load("timers")
    require(timers==dict(devices=["Hyper-V clockevent"]*6,deadline=[False]*6),"clock events")
    formats = load("formats")
    require(set(formats)=={"power/cpu_idle","sched/sched_waking","sched/sched_wakeup",
                           "sched/sched_switch"},"trace events")
    for event,body in formats.items():
        require(body.startswith("name: "+event.split("/")[1]+"\n"),"event format")
    bins = load("binaries")
    common = json.loads((w.ENGINE/"rules/repeat/tables/binaries.json").read_bytes())
    for name in ("native","kfixed"):
        require(bins[f"b8/variants/{name}/bin/postgres"]==common[name],"server binary")
    kit = json.loads((w.HERE/"default/samples/check/binaries.json").read_bytes())
    require(bins["pgworkbench"]==kit["workbench"] and bins["b8/inst/lib/libpq.so"]==kit["libpq"],
            "Workbench or libpq")
    items,windows = unpack(folder,stage),load("windows")
    require(len(items)==len(windows)==20,"twenty blocks")
    require({p.name for p in folder.iterdir()}=={f"{i:02d}.txt.gz" for i in range(20)}|
            {"machine.json","timers.json","binaries.json","formats.json","runs.tar.gz","windows.json"},"file list")
    clients = [int(x["client"]) for x in windows]
    require(len(set(clients))==4 and min(clients)>1 and
            all(len(set(clients[i:i+5]))==1 for i in range(0,20,5)),"cluster marker processes")
    connections,directions = [],[]
    for i,((job,rank,g,block),meta) in enumerate(zip(items,windows)):
        validate(meta,i,g["code"],rank,block[5])
        with gzip.open(folder/f"{i:02d}.txt.gz") as f:
            raw = f.read(8*1024**2+1)
        require(0<len(raw)<=8*1024**2,"trace size")
        begin,end = meta["start_ns"],meta["end_ns"]
        entries = {j:meta["buffers"][f"cpu{j}"]["entries"] for j in range(6)}
        stream = list(events.parse(raw.decode("utf-8"),i,begin,end,entries))
        links = [(x["pid"],x["sessions"][0]["pid"],x["cpus"][0],x["backend_cpus"][0])
                 for x in g["workers"]]
        changes,switches = window_time.inspect(stream,meta["client"],links,host["idle"],begin,end)
        matches,counters = events.pending(stream,links,begin,end)
        n = g["calls"]
        for j,(times,pair,sample) in enumerate(zip(matches,links,block[7:])):
            require(pair[1]==sample[3],"wrong connection")
            prefix = dict(window=i,case=job[0],build=job[2],layout=c.POLICIES[g["code"]],
                          reader=j,calls=n,same=int(pair[2]==pair[3]))
            costs = events.durations(times,n)
            require(costs["wake_us"]<=block[5]/(n*1000)+.002,"excess coverage")
            counts = window_time.idle(times,changes,pair,n)
            extra = {}
            if len(links)==1:
                extra = window_time.outside(times,switches,pair,begin,end,n)
                require(abs(sum(extra.values())+costs["wake_us"]-block[5]/960000)<1e-8,"time budget")
            connections.append(dict(**prefix,wall_us=block[5]/960000,loop_us=(sample[2]-sample[1])/(1000*n),
                                    **costs,client_queue_us=sample[5]/(1000*n),
                                    backend_queue_us=sample[8]/(1000*n),**counts,
                                    **{k:extra.get(k) for k in OUTSIDE}))
            for d in ("request","reply"):
                stats = counters[j,d]
                values = {k:stats[k] for k in ("attempt","matched","idle","active","idle_unknown",
                                               "missing_wakeup","duplicate","no_switch","interrupted")}
                directions.append(dict(**prefix,direction=d,**values,
                                       **events.durations([t for t in times if t[0]==d],n)))
    require(len(connections)==56 and len(directions)==112,"socket count")
    for d in ("request","reply"):
        for layout in c.GROUPS:
            require(sum(r["matched"] for r in directions
                        if r["layout"]==layout and r["direction"]==d)>0,"no wakeups in group")
    return host,bins,connections,directions


OUTSIDE = ("client_only_us","backend_only_us","both_us","neither_us")


def leftover(rows):
    for mode,starts in (("default","d"),("poll","p")):
        for layout in c.GROUPS:
            group = [r for r in rows if r["boot"].startswith(starts) and r["layout"]==layout]
            for same in sorted({r["same"] for r in group}):
                items = [r for r in group if r["same"]==same]
                single = layout in ("one","apart")
                require(len(items)==(8 if single else 16 if layout=="half" else 32),"windows")
                yield dict(mode=mode,layout=layout,same=same,
                           **{k:sum(r[k] for r in items) for k in
                              ("calls","matched","ties","no_prior","idle_clear")},
                           **{k:mean(r[k] for r in items) for k in ("before_us","before_idle_us")},
                           **{k:mean(r[k] for r in items) if single else None for k in OUTSIDE})


def summarize(rows):
    for layout in c.GROUPS:
        for same in sorted({r["same"] for r in rows if r["layout"]==layout}):
            selected = [r for r in rows if r["layout"]==layout and r["same"]==same]
            require(len(selected)>0,"no sockets")
            yield dict(layout=layout,same=same,connections=len(selected),
                       **{k:mean(r[k] for r in selected)
                          for k in ("wall_us","loop_us","wake_us","before_us","after_us","overlap_us",
                                    "client_queue_us","backend_queue_us")})


def combined(directions):
    counts = ("calls","attempt","matched","idle","active","idle_unknown",
              "missing_wakeup","duplicate","no_switch","interrupted")
    for mode,starts in (("default","d"),("poll","p")):
        for layout in c.GROUPS:
            rows = [r for r in directions if r["boot"].startswith(starts) and r["layout"]==layout]
            for same in sorted({r["same"] for r in rows}):
                for direction in ("request","reply"):
                    group = [r for r in rows if r["same"]==same and r["direction"]==direction]
                    total = {k:sum(r[k] for r in group) for k in counts}
                    require(total["matched"]==sum(total[k] for k in ("idle","active","idle_unknown")),
                            "idle accounting")
                    require(total["calls"]==(3840 if layout=="half" else 7680),"direction count")
                    yield dict(mode=mode,layout=layout,same=same,direction=direction,**total,
                               **{k:mean(r[k] for r in group) for k in ("before_us","after_us","wake_us")})


def measured(summary):
    fields = ("wall_us","loop_us","before_us","after_us","wake_us","overlap_us",
              "client_queue_us","backend_queue_us")
    for mode,starts in (("default","d"),("poll","p")):
        result = {}
        for layout in c.GROUPS:
            rows = [r for r in summary if r["boot"].startswith(starts) and r["layout"]==layout]
            for same in sorted({r["same"] for r in rows}):
                group = [r for r in rows if r["same"]==same]
                require(len(group)==2,"boots")
                result[layout,same] = {k:mean(r[k] for r in group) for k in fields}
                yield dict(mode=mode,layout=layout,same=same,**result[layout,same])
        for a,b,n in (("apart","one","split1"),("across","together","cross4")):
            yield dict(mode=mode,layout=n,same=None,**{
                k:result[a,0][k]-result[b,1][k] for k in fields})


def inspect(src,out):
    connections,directions,summary = [],[],[]
    binaries = machine_info = None
    pilots = []
    for boot in ("pilot-d","pilot-p"):
        h,b,conn,dirs = read(src/boot,"tcheck")
        pilots.append(dict(boot=boot,attempts=sum(r["attempt"] for r in dirs),
                           matched=sum(r["matched"] for r in dirs)))
        if not binaries:
            binaries,machine_info = b,h
        mode = "default" if boot=="pilot-d" else "poll"
        require(b==binaries and h==machine_info|dict(idle=mode),"pilot setup")
    for boot in ("d1","p1","p2","d2"):
        host,bins,conn,dirs = read(src/boot,"t1")
        mode = "default" if boot[0]=="d" else "poll"
        require(bins==binaries and host==machine_info|dict(idle=mode),"different setup")
        for store,items in ((connections,conn),(directions,dirs),(summary,summarize(conn))):
            store.extend(dict(boot=boot,**r) for r in items)
    out.mkdir()
    for name,rows in (("connections",connections),("directions",directions),("means",summary)):
        save(out/(name+".csv"),rows)
    save(out/"pilots.csv",pilots)
    save(out/"events.csv",list(combined(directions)))
    save(out/"idle.csv",list(leftover(connections)))
    save(out/"comparison.csv",list(measured(summary)))
    print("Matched 16 Workbench clusters and 80 trace windows plus two separate pilots")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,default=c.HERE/"traces")
    cli.add_argument("--out",type=Path)
    cli.add_argument("--pilot",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    if args.pilot:
        h,b,conn,dirs = read(args.pilot,"tcheck")
        print(h["idle"],"attempts",sum(v["attempt"] for v in dirs),"matched",sum(v["matched"] for v in dirs))
        for line in summarize(conn):
            print(line)
    elif args.out:
        inspect(args.source,args.out)
    else:
        with TemporaryDirectory() as d:
            tables = Path(d)/"tables"
            inspect(args.source,tables)
            saved = c.HERE/"tables"
            require({p.name:p.read_bytes() for p in tables.iterdir()}==
                    {p.name:p.read_bytes() for p in saved.iterdir()},"tables")
