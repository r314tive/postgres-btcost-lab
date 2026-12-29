"""Recalculate the four-reader comparison directly from parent timers."""
from collections import Counter
from itertools import product
from pathlib import Path
import json
import re
import tarfile

HERE = Path(__file__).resolve().parent
# 12 histories, both orders, four B blocks, 960 calls. ns to µs.
UNIT = 12 * 2 * 4 * 960 * 1000


def epoch(path,i):
    totals = Counter()
    seen = set()
    with tarfile.open(path,"r:gz") as archive:
        for member in archive:
            if not re.fullmatch(fr"results/w{i}/[0-9]{{4}}\.json",member.name):
                continue
            row = json.loads(archive.extractfile(member).read())
            build = row["build"]
            if build not in ("kpool","kfixed"):
                continue
            job = (row["case"],row["rep"],build)
            assert job not in seen and row["wb"]["status"]=="passed"
            seen.add(job)
            groups = row["catalog"]["steps"]["scale"]["groups"]
            group, = (g for g in groups if g["n"]==4)
            assert group["calls"]==240
            blocks = set()
            for mode,arm,pair,hot,first,ns,monitor,*workers in group["blocks"]:
                if mode not in (0,1):
                    continue
                work = sorted(w[0] for w in workers)
                assert work==([0,0,0,240] if mode else [60]*4)
                assert max(w[2] for w in workers)<=ns
                assert (mode,arm,pair) not in blocks
                blocks.add((mode,arm,pair))
                totals[build,arm,mode] += ns
            assert blocks==set(product(range(2),range(2),range(4)))
    cases = {c for c,_,_ in seen}
    assert len(cases)==12 and seen==set(product(cases,range(2),("kpool","kfixed")))

    def saved(arm,mode):
        return totals["kpool",arm,mode]-totals["kfixed",arm,mode]

    even,packed = saved(1,0),saved(1,1)
    control = saved(0,1)-saved(0,0)
    return even,packed,packed-even,control,packed-even-control,totals["kpool",1,0]


def report():
    print("Elapsed microseconds saved per completed call, kpool minus kfixed")
    print("Epoch     Even   Packed    Change   Control   Adjusted")
    rows = []
    for i in range(1,7):
        path = HERE/"runs"/f"{i:02d}.tar.gz"
        if not path.exists():
            print("Waiting for all six epochs")
            return
        row = epoch(path,i)
        rows.append(row)
        print(f"{i:>5}", *(f"{v/UNIT:+9.4f}" for v in row[:5]))
    total = [sum(v) for v in zip(*rows)]
    print(" Mean",*(f"{v/(6*UNIT):+9.4f}" for v in total[:5]))
    draws = sorted(sum(rows[i][2] for i in draw) for draw in product(range(6),repeat=6))
    lo,hi = draws[1166]/(6*UNIT),draws[-1167]/(6*UNIT)
    print(f"Change {100*total[2]/total[5]:+.2f}% of the even baseline")
    print(f"95% epoch interval {lo:+.4f} to {hi:+.4f} microseconds per call")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("run without -O")
    report()
