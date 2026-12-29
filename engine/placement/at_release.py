"""Two checks using only pre-release placement as a predictor."""
from collections import defaultdict
from itertools import product

import positions as p
from estimate import mean
from positions import require

POLICIES = ("wide","four")
FIELDS = ("local","square","local_time","mixed","apart","apart_last")


def readings(workers,elapsed):
    """Four active sockets. Only the two CPU numbers before release enter x."""
    require(len(workers)==4,"expected four readers")
    apart = [w[12]!=w[13] for w in workers]
    x = 4-sum(apart)
    last = max(w[2] for w in workers)
    share = mean(far for w,far in zip(workers,apart) if w[2]==last)
    mixed = int(0<x<4)
    return dict(local=x,square=x*x,local_time=x*elapsed,mixed=mixed,
                apart=mean(apart)*mixed,apart_last=share*mixed)


def slope(group):
    # The four columns are averages of four equally weighted observations.
    def avg(k):
        return mean(r[k] for r in group)
    x = avg("local")
    var = avg("square")-x*x
    require(var>0,"all CPU counts equal")
    return (avg("local_time")-x*avg("elapsed"))/var


def last(rows):
    mixed = sum(4*r["mixed"] for r in rows)
    def rate(k):
        if mixed:
            return sum(4*r[k] for r in rows)/mixed
    return dict(blocks=len(rows)*4,mixed=int(mixed),share=rate("apart"),
                last=rate("apart_last"))


def contrast(index,case,arm,col):
    def gain(rep,mode):
        return (index[case,arm,rep,mode,"kpool"][col]-
                index[case,arm,rep,mode,"kfixed"][col])

    def change(rep):
        return gain(rep,"packed")-gain(rep,"even")

    return change(0)-change(1)


def tables(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["policy"] in POLICIES:
            groups[r["policy"],r["stage"]].append(r)
    samples,errors = [],[]
    for policy in POLICIES:
        train = [r for r in groups[policy,"t1"] if r["build"]=="native"]
        require(len(train)==96,"384 native blocks")
        coefficient = slope(train)
        for stage in p.STAGES:
            if stage.endswith("check"):
                continue
            group = groups[policy,stage]
            require(len(group)==384,"placement counts")
            native = [r for r in group if r["build"]=="native" and r["mode"]=="even"]
            require(len(native)==48,"192 even blocks")
            info = dict(policy=policy,stage=stage)
            samples.append(dict(**info,**last(native),slope=coefficient,
                                fit_s=sum(r["elapsed"]*.00384 for r in train),
                                read_s=sum(r["monitor"]*.00384 for r in train)))
            index = {(r["case"],r["arm"],r["rep"],r["mode"],r["build"]):r for r in group}
            require(len(index)==len(group),"duplicate observation")
            for c,a in product(p.study.CASES,"BA"):
                expected = coefficient*contrast(index,c,a,"local")
                actual = contrast(index,c,a,"elapsed")
                errors.append(dict(**info,case=c,arm=a,prediction=expected,
                                   observed=actual,error=abs(actual-expected),
                                   zero_error=abs(actual)))
    yield "before",samples
    yield "residuals",errors
