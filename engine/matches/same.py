"""Read the additional prediction in limit/same.md from the two input tables."""
from argparse import ArgumentParser
import csv
from io import StringIO
from itertools import product
from pathlib import Path
from statistics import fmean

import refresh as r

HERE = Path(__file__).resolve().parent


def summarize(seq):
    n = len(seq)
    r.require(n in (4,6),"four or six schedules")
    draws = sorted(sum(sample)/n for sample in product(seq,repeat=n))
    tail = len(draws)//40
    return dict(us=fmean(seq),us_lo=draws[tail],us_hi=draws[-1-tail],
                positive=sum(x>0 for x in seq),schedules=n)


def contrast(values,index,mix,use_live):
    # Positive means a larger saving when ANALYZE includes ver.
    def gain(u,n):
        def paid(z):
            observation = values[u][n][z][index]
            p = observation[mix]
            credit = -p["live"] if use_live else p["original"]-p["live"]
            return credit-observation["fee"]/100000
        return paid("with")-paid("without")
    result = {}
    for n in (128,129):
        for u in (473,715):
            result[f"u{u}v{n}"] = gain(u,n)
        result[str(n)] = result[f"u473v{n}"]-result[f"u715v{n}"]
    result["128-129"] = result["128"]-result["129"]
    return result


def rows(table):
    for setting,observations in table.items():
        first = 0 if setting=="local" else 2
        indices = range(first,6)
        misses = sum(observations[u][n][z][i]["paths"]!=
                     (["V"] if n==128 and z=="without" else ["U"])
                     for i,u,n,z in product(indices,r.COUNTS,(128,129),("with","without")))
        for mix,live in product(r.MIXES,(False,True)):
            series = [contrast(observations,i,mix,live) for i in indices]
            for label in series[0]:
                seq = [d[label] for d in series]
                primary = not live and mix=="packed" and label=="128-129"
                yield dict(setting=setting,mix=mix,basis="live" if live else "original minus live",
                           contrast=label,**summarize(seq),route_misses=misses,
                           at_least_one=int(fmean(seq)>=1) if primary else "",
                           **{f"r{i+1}":"" if i<first else series[i-first][label] for i in range(6)})


def report(folder):
    table = r.prepare(r.read(folder/"prices.csv"),r.read(folder/"plans.csv"))
    data = list(rows(table))
    stream = StringIO()
    writer = csv.DictWriter(stream,fieldnames=data[0].keys(),lineterminator="\n")
    writer.writeheader()
    for d in data:
        if d["at_least_one"]!="":
            print(d["setting"],d["schedules"],"schedules, difference %+.3f," % d["us"],
                  d["positive"],"positive, route misses",d["route_misses"])
        writer.writerow({k:f"{v:.8f}" if isinstance(v,float) else v for k,v in d.items()})
    return stream.getvalue().encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("--out",type=Path,help="write to a new CSV")
    choices = cli.add_mutually_exclusive_group()
    choices.add_argument("--tables",type=Path,help="tables from check_limit.py --local")
    choices.add_argument("--ubuntu",action="store_true",help="read the Ubuntu records")
    args = cli.parse_args()
    r.require(args.out or not args.tables,"use --out with --tables")
    stored = HERE/("ubuntu" if args.ubuntu else "limit")
    folder = stored/("cutoffs/tables" if args.ubuntu else "tables")
    result = report(args.tables or folder)
    if args.out:
        with args.out.open("xb") as f:
            f.write(result)
    else:
        r.require(result==(stored/"same.csv").read_bytes(),"saved contrasts")
        print("Matched the contrasts at 128 and 129.")
