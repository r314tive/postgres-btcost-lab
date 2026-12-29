"""Follow the reader with all 240 calls on key 7 in the earlier runs and the CPU test."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
import csv
import json
import re
import tarfile

from previous import HERE, OLD, STAGES, check, csv_bytes, middle

BUILDS = ("kpool","kfixed")
ARMS = ("A","B","B-A")
NAMES = ("saved","seven","after","collect","start","others")
UNIT = 4*960*1000  # sum of four blocks in ns to µs per completed lookup


def clocks(wall,workers,h):
    check(len(workers)==4 and h in range(4),"four readers")
    check([w[0] for w in workers]==[240*(i==h) for i in range(4)],"work")
    check(all(0<=w[1]<w[2]<=wall for w in workers),"worker clock")
    f = [w[2] for w in workers]
    last = max(f)
    # Store the sum for the other three. Divide by three after aggregation.
    return wall,f[h],last-f[h],wall-last,workers[h][1],sum(f)-f[h]


def packed(blocks,old):
    cells = {}
    check(len(blocks)==(32 if old else 16),"block count")
    for pos,block in enumerate(blocks):
        mode,arm,slot = block[:3]
        if mode!=(2 if old else 1):
            continue
        if old:
            # The third field was the release order in the first client.
            check(slot==pos%4 and (pos//4+slot)%4==mode,"order")
            pair = h = pos//8
            wall,workers = block[3],block[4:]
        else:
            pair,h,wall,workers = slot,block[3],block[5],block[7:]
        check((arm,pair) not in cells,"duplicate block")
        cells[arm,pair] = clocks(wall,workers,h)
    check(set(cells)==set(product(range(2),range(4))),"missing block")
    for a in range(2):
        rows = [cells[a,p] for p in range(4)]
        yield tuple(map(sum,zip(*rows))),sum(r[2]==0 for r in rows)


def receipts(path,stages):
    binaries = json.loads((HERE/"tables/binaries.json").read_bytes())
    with tarfile.open(path) as archive:
        for member in archive:
            m = re.fullmatch(r"results/(\w+)/\d{4}\.json",member.name)
            if not m or m[1] not in stages:
                continue
            row = json.loads(archive.extractfile(member).read())
            b = row["build"]
            if b not in BUILDS:
                continue
            check(row["stage"]==m[1] and row["arm"]=="pinned-live" and
                  row["binary_sha"]==binaries[b] and row["wb"]["status"]=="passed" and
                  row["wb"]["exit_code"]==0 and row["rep"] in (0,1),"receipt")
            yield m[1],row["case"],b,row["rep"],row["catalog"]["steps"]


def difference(x,y):
    return tuple(a-b for a,b in zip(x,y,strict=True))


def summarize(jobs,cases,old,run,policy,reference):
    reps = 6 if old else 2
    check(len(cases)==12 and set(jobs)==set(product(cases,BUILDS,range(reps))),"coverage")
    times = defaultdict(list)
    last = Counter()
    for (c,b,i),blocks in sorted(jobs.items()):
        (a,na),(z,nz) = packed(blocks,old)
        last[b,"A"] += na
        last[b,"B"] += nz
        for arm,value in zip(ARMS,(a,z,difference(z,a))):
            times[c,b,arm].append(value)
    for arm in ARMS:
        def center(c,b):
            # For B-A keep the components of the two middle within-cluster differences.
            v = middle(times[c,b,arm],old)
            if old:
                label = {"A":"off_us","B":"on_us","B-A":"paired_us"}[arm]
                want = float(reference[c,b][label])
                check(abs((v[0] if arm!="B-A" else -v[0])/UNIT-want)<1e-10,"old median")
            return v
        def avg(b):
            return [x/UNIT for x in middle([center(c,b) for c in sorted(cases)],False)]
        base,test = map(avg,BUILDS)
        d = dict(zip(NAMES,difference(base,test)))
        d["others"] /= 3
        check(abs(d["saved"]-d["seven"]-d["after"]-d["collect"])<1e-10,"sum")
        if not old:
            check(abs(d["saved"]-reference[policy,str(run),arm])<5.1e-9,"epoch")
        counts = [last[b,arm] if arm!="B-A" else "" for b in BUILDS]
        yield dict(series=policy,run=run,arm=arm,pool=base[0],fixed=test[0],**d,
                   pool_last=counts[0],fixed_last=counts[1],blocks=12*reps*4)


def rows():
    cases = None
    for run,folder in (("first",OLD),("repeat",OLD/"repeat")):
        with (folder/"tables/cases.csv").open(newline="") as f:
            old = {(r["case"],r["build"]):r for r in csv.DictReader(f) if r["mode"]=="one"}
        labels = {c for c,b in old}
        check(cases is None or cases==labels,"different histories")
        cases = labels
        jobs = {}
        for stage,c,b,rep,steps in receipts(folder/"runs.tar.gz",STAGES):
            key = c,b,2*STAGES.index(stage)+rep
            check(key not in jobs,"duplicate job")
            jobs[key] = steps["readers"]["blocks"]
        yield from summarize(jobs,cases,True,run,"earlier",old)
    with (HERE/"tables/epoch_rows.csv").open(newline="") as f:
        ref = {(r["policy"],r["epoch"],r["arm"]):float(r["packed"])
               for r in csv.DictReader(f) if r["profile"]=="pin"}
    for i in range(1,7):
        groups = defaultdict(dict)
        for stage,c,b,rep,steps in receipts(HERE/f"runs/{i:02}.tar.gz",[f"p{i}"]):
            for g in steps["scale"]["groups"]:
                if g["code"] not in (0,1,2):
                    continue
                policy = ("wide","four","paired")[g["code"]]
                check(g["n"]==4 and g["calls"]==240 and (c,b,rep) not in groups[policy],"group")
                groups[policy][c,b,rep] = g["blocks"]
        for policy in ("wide","four","paired"):
            yield from summarize(groups[policy],cases,False,i,policy,ref)


def table():
    data = list(rows())
    check(len(data)==60,"series")
    return csv_bytes([{k:(f"{v:.8f}" if isinstance(v,float) else v)
                       for k,v in r.items()} for r in data])


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    data = table()
    if args.out:
        with args.out.open("xb") as file:
            file.write(data)
    else:
        check(data==(HERE/"finish.csv").read_bytes(),"different table")
    print("Matched the earlier medians and the six CPU placement runs on Packed")
