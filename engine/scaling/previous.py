"""Decompose the two published four-reader estimates using their own median clusters."""
import csv
import json
from pathlib import Path
from statistics import mean
import tarfile
from collections import defaultdict, Counter
from argparse import ArgumentParser

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "readers"
FIELDS = ("elapsed", "release", "work", "tail", "reply")
MODES = ("only8", "even", "one", "only7")
STAGES = ("cfirst", "csecond", "cthird")
IDS = ("kpool", "kfixed", "kplus", "native", "klinear")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def parts(wall, start, finish):
    """Sum worker intervals with integer arithmetic. Units are n times ns."""
    n = len(start)
    last = max(finish)
    check(n == len(finish) and last <= wall and
          all(0 <= a < b for a,b in zip(start,finish)), "worker times")
    x = (n*wall, sum(start), sum(finish)-sum(start),
         n*last-sum(finish), n*(wall-last))
    check(x[0] == sum(x[1:]), "wall identity")
    return x


def middle(rows, center=True):
    # Keep the components of the two observations used in the median.
    # Taking separate medians for the components would lose the identity.
    if center:
        check(len(rows) % 2 == 0, "odd number of clusters")
        half = len(rows)//2
        rows = sorted(rows, key=lambda x:x[0])[half-1:half+1]
    return [mean(col) for col in zip(*rows)]


def read(folder):
    observations = defaultdict(dict)
    late = Counter()
    plans = defaultdict(set)
    with tarfile.open(folder / "runs.tar.gz") as t:
        for record in t:
            name = record.name.split("/")
            if name[0] != "results" or name[1] not in STAGES or not name[2][:4].isdigit():
                continue
            row = json.load(t.extractfile(record))
            b, c = row["build"], row["case"]
            data = row["catalog"]["steps"]["readers"]
            i = 2*STAGES.index(row["stage"])+row["rep"]
            for session in data["sessions"]:
                plan = session["plans"][1][0]["Plan"]
                plans[c,b].add((plan.get("Route","U"),plan.get("Decision","plain")))
            totals = defaultdict(list)
            for m,arm,_,wall,*workers in data["blocks"]:
                k,start,finish = zip(*workers)
                if m not in (1,2):
                    continue
                totals[MODES[m],arm].append(parts(wall,start,finish))
                if m == 2 and arm == 1:
                    late[b,"blocks"] += 1
                    late[b,"last"] += finish[k.index(240)] == max(finish)
            check(len(totals)==4, "blocks")
            for (m,arm),values in totals.items():
                sample = observations[c,b,m,arm]
                check(i not in sample and len(values)==4, "block count")
                sample[i] = tuple(map(sum,zip(*values)))
    check(len(observations)==12*5*4 and all(len(v)==6 for v in observations.values()),
          "coverage")
    return observations, late, plans


def decompose(obs, cases, ref, build, arm, center=True):
    # Each cluster contains four blocks per mode with four active readers.
    scale = 4*4*960*1000
    by_case = []
    for c in cases:
        def avg(b,m):
            data = obs[c,b,m,arm]
            return middle([data[i] for i in range(6)], center)
        columns = zip(avg(ref,"one"),avg(build,"one"),avg(ref,"even"),avg(build,"even"))
        by_case.append([(v-w-x+y)/scale for v,w,x,y in columns])
    effects = middle(by_case, False)
    check(abs(effects[0]-sum(effects[1:]))<1e-10,"effects")
    return effects, by_case


def rows():
    records = []
    cases_out = []
    for label,folder in (("first",OLD), ("repeat",OLD/"repeat")):
        data,late,plans = read(folder)
        cases = sorted({c for c,*_ in data})
        with (folder/"tables/placement.csv").open(newline="") as f:
            original = {(r["baseline"],r["build"]):float(r["d_us"]) for r in csv.DictReader(f)}
        for b in ("kfixed","kplus","klinear"):
            for arm,center in [(1,True),(0,True),(1,False)]:
                effect,each = decompose(data,cases,"kpool",b,arm,center)
                if arm and center:
                    check(abs(effect[0]-original["kpool",b])<1e-10,"old measurement")
                    for c,x in zip(cases,each):
                        routes = " ".join(sorted(set(p[0] for p in plans[c,b])))
                        cases_out.append(dict(run=label,build=b,case=c,plans=routes,
                                               **dict(zip(FIELDS,x))))
                records.append(dict(run=label,build=b,arm="AB"[arm],
                          statistic="median" if center else "mean",
                          **dict(zip(FIELDS,effect)),
                          hot_last=late[b,"last"] if arm else "",
                          pool_hot_last=late["kpool","last"] if arm else "",
                          blocks=late[b,"blocks"] if arm else ""))
    return records,cases_out


def csv_bytes(rows):
    import io
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--verify",action="store_true")
    args = ap.parse_args()
    for name,results in zip(("previous.csv","previous-cases.csv"),rows()):
        target = HERE/name
        raw = csv_bytes(results)
        if args.verify:
            check(target.read_bytes()==raw, name)
        else:
            target.write_bytes(raw)
        print(name,len(results))
