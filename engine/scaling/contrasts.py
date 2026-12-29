"""Convert verified cluster means into matched differences."""
from collections import defaultdict
from itertools import combinations, product
from math import fsum
from statistics import median
import json

import study
import estimate as est
from estimate import mean, interval, columns, subtract
from evidence import require
from verify import CLOCKS, STATS, EXTRA

TRAINING = json.loads((study.HERE.parent/"confidence/tables/training-cost.json").read_bytes())
FEE = dict(native=0., kpool=0., kfixed=0., kplus=TRAINING["total_s"],
           klinear=TRAINING["total_s"]+TRAINING["linear_seconds"])
TARGET = ("kpool","kfixed")


def project(base, build, effect, millions=100):
    fee = FEE[build] - FEE[base]
    net = {k:effect[v]*millions-fee for k,v in (
        ("net_s","saved"), ("net_lo","saved_lo"), ("net_hi","saved_hi"))}
    volume = fee/effect["saved"] if fee>0 and effect["saved"]>0 else None
    return dict(fee_s=fee,**net,break_even_m=volume)


def conditions():
    for i,profile in enumerate(study.PROFILES):
        for _,n,length,policy in sorted(study.groups(i,0,0)):
            yield profile,policy,n,n*length


def identifier(key):
    return dict(zip(("profile","policy","readers","calls"),key))


def partition(rows):
    by = {k:[] for k in conditions()}
    for row in rows:
        profile = study.PROFILES[study.INFO[row["stage"]][0]]
        by[profile,row["policy"],row["n"],row["calls"]].append(row)
    return {k:Cell(k,seq) for k,seq in by.items()}


def metric(obs, k):
    if k=="cpu":
        return obs["client"]+obs["backend"]
    if k=="queue":
        return obs["client_wait"]+obs["backend_wait"]
    return obs[k]


class Cell:
    """One reader count and placement. Keep both orders of each epoch."""

    def __init__(self, key, seq):
        self.key = key
        self.id = identifier(key)
        profile,policy,n,calls = key
        self.builds = study.BUILDS if profile=="width" else study.BUILDS[:-1]
        self.modes = study.MODES if profile=="width" else study.MODES[:2]
        self.arms = ("B",) if profile=="startup" else ("A","B")
        self.measured = profile!="startup" and policy!="plain"
        self.fields = CLOCKS+EXTRA+(STATS+("cpu","queue") if self.measured else ())
        cells = {}
        for row in seq:
            _,e = study.INFO[row["stage"]]
            slot = (row["build"],row["mode"],row["arm"],row["case"],e,row["rep"])
            require(slot not in cells, slot)
            cells[slot] = row
        axes = (self.builds,self.modes,self.arms,study.CASES,range(est.N),range(2))
        require(set(cells)==set(product(*axes)), ("incomplete",key))
        self.data = cells
        self.cache = {}

    def series(self, build, mode, arm="B", k="elapsed", case=None):
        """For each history use epoch 1 forward, epoch 1 reverse, ..., epoch 6 reverse."""
        if arm=="B-A":
            return subtract(self.series(build,mode,"B",k,case),
                            self.series(build,mode,"A",k,case))
        cases = study.CASES if case is None else (case,)
        return tuple(metric(self.data[build,mode,arm,c,e,r],k)
                     for c,e,r in product(cases,range(est.N),range(2)))

    def epochs(self, build, mode, arm="B", k="elapsed", case=None):
        key = (build,mode,arm,k,case)
        if key not in self.cache:
            s = self.series(*key)
            self.cache[key] = tuple(mean(s[2*i::2*est.N]+s[2*i+1::2*est.N])
                                    for i in range(est.N))
        return self.cache[key]

    def middle(self, build, mode, arm):
        return mean(median(self.series(build,mode,arm,case=c)) for c in study.CASES)

    def gain(self, base, build, mode, arm="B", k="elapsed", case=None):
        return subtract(self.epochs(base,mode,arm,k,case),self.epochs(build,mode,arm,k,case))

    def difference(self, base, build, arm="B", k="elapsed", case=None):
        return subtract(self.gain(base,build,"packed",arm,k,case),
                        self.gain(base,build,"even",arm,k,case))

    def summary(self, base, build, arm):
        d = self.difference(base,build,arm)
        pctbase = self.epochs(base,"even")
        parts = {k:mean(self.difference(base,build,arm,k)) for k in CLOCKS[1:]}
        require(abs(fsum(parts.values())-mean(d))<1e-8,"interaction decomposition")
        by_case = [mean(self.difference(base,build,arm,case=c)) for c in study.CASES]
        require(abs(mean(by_case)-mean(d))<1e-8, "case weights")
        med = [self.middle(base,m,arm)-self.middle(build,m,arm) for m in study.MODES[:2]]
        elo,ehi = est.leave_one_out(d)
        clo,chi = est.leave_one_out(by_case)
        row = dict(**self.id,base=base,build=build,arm=arm,
                   even=mean(self.gain(base,build,"even",arm)),
                   packed=mean(self.gain(base,build,"packed",arm)),
                   **columns("d",d),**columns("pct",d,pctbase),**parts,
                   median_d=med[1]-med[0], drop_epoch_min=elo,drop_epoch_max=ehi,
                   drop_case_min=clo,drop_case_max=chi,
                   **{f"e{i+1}":x for i,x in enumerate(d)})
        return row

    def rates(self):
        for b,m,a in product(self.builds,self.modes,self.arms):
            values = {k:mean(self.epochs(b,m,a,k)) if k in self.fields else None
                      for k in CLOCKS[1:]+EXTRA+STATS+("cpu","queue")}
            yield dict(**self.id,build=b,mode=m,arm=a,
                       **columns("elapsed",self.epochs(b,m,a)),**values)

    def comparisons(self):
        for (base,build),m in product(combinations(self.builds,2),self.modes):
            d = est.paired(self.epochs(base,m),self.epochs(build,m))
            case = [mean(self.gain(base,build,m,case=c)) for c in study.CASES]
            yield dict(**self.id,mode=m,base=base,build=build,**d,**project(base,build,d),
                       positive_cases=sum(x>0 for x in case),
                       smallest=min(case),largest=max(case))

    def loads(self):
        for b in self.builds:
            even,packed = (self.epochs(b,m,"B") for m in study.MODES[:2])
            penalty = subtract(packed,even)
            yield dict(**self.id,build=b,even=mean(even),packed=mean(packed),
                       **columns("extra",penalty),**columns("pct",penalty,even))

    def within(self):
        if "A" in self.arms:
            for b,m in product(self.builds,self.modes):
                d = est.paired(self.epochs(b,m,"A"),self.epochs(b,m,"B"))
                yield dict(**self.id,build=b,mode=m,**d)

    def interactions(self):
        arms = ("B","A","B-A") if "A" in self.arms else ("B",)
        for (base,build),a in product(combinations(self.builds,2),arms):
            yield self.summary(base,build,a)

    def histories(self):
        for case,build in product(study.CASES,self.builds):
            rows = [self.data[build,m,"B",case,e,r] for m,e,r in
                    product(self.modes,range(est.N),range(2))]
            paths = "".join(sorted(set("".join(row["paths"] for row in rows))))
            timings = {m:mean(self.epochs(build,m,case=case)) if m in self.modes else None
                       for m in study.MODES}
            yield dict(**self.id,case=case,build=build,key7_plan=paths,**timings)

    def epoch_rows(self):
        """One paired interaction per epoch and its additive parts for kfixed."""
        for arm in (("B","A","B-A") if "A" in self.arms else ("B",)):
            d = {k:self.difference(*TARGET,arm,k) if k in self.fields else (None,)*est.N
                 for k in CLOCKS+("cpu","queue","last_cpu","last_wait")}
            for i in range(est.N):
                yield dict(**self.id,arm=arm,epoch=i+1,
                           even=self.gain(*TARGET,"even",arm)[i],
                           packed=self.gain(*TARGET,"packed",arm)[i],
                           **{name:seq[i] for name,seq in d.items()})

    def pooled(self,k):
        """B, the four common builds and the two mixes, with equal weights."""
        all_b = [self.epochs(b,m,"B",k) for b,m in product(study.BUILDS[:-1],study.MODES[:2])]
        return tuple(map(mean,zip(*all_b)))


def pooled(cells):
    """Use the same four builds, on B only, at every width and placement."""
    for cell in cells.values():
        for k in ("elapsed","work","gap","cpu","queue","client_wait","backend_wait","monitor"):
            if k not in cell.fields:
                continue
            values = cell.pooled(k)
            yield dict(**cell.id,metric=k,**columns("us",values),
                       **{f"e{i+1}":x for i,x in enumerate(values)})


def spread(c,a):
    by_mode = {}
    for mode in c.modes:
        base,build = TARGET
        by_mode[mode] = subtract(c.series(base,mode,a),c.series(build,mode,a))
    by_mode["D"] = subtract(by_mode["packed"],by_mode["even"])
    for mode,seq in by_mode.items():
        epochs = tuple(mean(seq[2*i::2*est.N]+seq[2*i+1::2*est.N]) for i in range(est.N))
        gap = [abs(x-y) for x,y in zip(seq[::2],seq[1::2])]
        gap_epochs = tuple(mean(gap[i::est.N]) for i in range(est.N))
        yield dict(**c.id,arm=a,mode=mode,**columns("estimate",epochs),
                   smallest=min(epochs),largest=max(epochs),
                   **columns("mean_absolute",gap_epochs),median_absolute=median(gap))


def disagreement(cell,arm,k):
    """Absolute difference in D before averaging the two orders."""
    def saved(mode):
        return subtract(*(cell.series(b,mode,arm,k) for b in TARGET))
    d = subtract(saved("packed"),saved("even"))
    values = tuple(abs(x-y) for x,y in zip(d[::2],d[1::2]))
    require(len(values)==est.N*len(study.CASES),"order count")
    return tuple(mean(values[i::est.N]) for i in range(est.N))


def changes_in_spread(cells):
    for profile,counts in (("width",study.COUNTS),("startup",study.FRESH),("pin",())):
        groups = {policy if profile=="pin" else n:cell
                  for (p,policy,n,_),cell in cells.items() if p==profile}
        if counts:
            pairs = zip(counts,counts[1:])
        else:
            pairs = (("wide","four"),("four","paired"),("four","two"),
                     ("wide","long"),("wide","plain"))
        for old,new in pairs:
            a,b = groups[old],groups[new]
            for arm,k in product(a.arms,("elapsed","work","gap")):
                x,y = (disagreement(c,arm,k) for c in (a,b))
                moves = subtract(y,x)
                yield dict(profile=profile,before=old,after=new,arm=arm,metric=k,
                           first=mean(x),second=mean(y),**columns("change",moves),
                           **{f"e{i}":z for i,z in enumerate(moves,1)})


def cluster_means(cell,k):
    for b in study.BUILDS[:-1]:
        a,z = (cell.series(b,m,"B",k) for m in study.MODES[:2])
        for x,y in zip(a,z):
            yield (x+y)/2


def placement(cells):
    pin = {k[1]:v for k,v in cells.items() if k[0]=="pin"}
    for x,y in (("paired","four"), ("two","four"), ("long","wide"), ("plain","wide")):
        a,b = pin[x],pin[y]
        for k in ("elapsed","gap","cpu","queue","last_wait","monitor","D","D_gap"):
            if k.startswith("D"):
                field = "gap" if k=="D_gap" else "elapsed"
                left,right = [cell.difference(*TARGET,k=field) for cell in (a,b)]
            elif k in a.fields and k in b.fields:
                left,right = [cell.pooled(k) for cell in (a,b)]
            else:
                continue
            delta = subtract(left,right)
            count = lower = middle = None
            if not k.startswith("D"):
                # Both settings ran inside one cluster. D spans two builds.
                work = subtract(tuple(cluster_means(a,k)),tuple(cluster_means(b,k)))
                require(abs(mean(work)-mean(delta))<1e-8,"cluster weights")
                count = len(work)
                lower = sum(v<0 for v in work)
                middle = median(work)
            yield dict(left=x,right=y,metric=k,left_us=mean(left),right_us=mean(right),
                       clusters=count,lower_on_left=lower,median_change=middle,
                       **columns("change",delta),
                       **{f"e{i+1}":v for i,v in enumerate(delta)})


def tables(cells):
    for name in ("rates","comparisons","loads","within","interactions","histories","epoch_rows"):
        yield name, [row for cell in cells.values() for row in getattr(cell,name)()]
    yield "spread",[r for c in cells.values() for a in c.arms for r in spread(c,a)]
    yield "spread_changes",list(changes_in_spread(cells))
    yield "pooled",list(pooled(cells))
    yield "placement",list(placement(cells))
