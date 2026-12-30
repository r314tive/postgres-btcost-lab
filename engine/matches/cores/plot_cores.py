"""Change when six vCPU threads share three cores. One row per schedule."""
from argparse import ArgumentParser
import csv
from math import isfinite
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from figure import axis, HEADER, require

PANELS = (("native","relative","percent"),("against_stock","difference","us"))


def observations(rows):
    want = {(k,idle+"_"+op):unit for k,op,unit in PANELS for idle in "DP"}
    found = {}
    for r in rows:
        key = r["measure"],r["contrast"]
        if r["mix"]!="packed" or key not in want:
            continue
        require(key not in found and r["unit"]==want[key],"duplicate or wrong unit")
        v = tuple(float(r[f"r{i}"]) for i in range(1,7))
        require(all(map(isfinite,v)) and abs(fmean(v)-float(r["value"]))<2e-8,"mean")
        require(sum(x>0 for x in v)==int(r["positive"]),"signs")
        found[key] = v
    require(set(found)==set(want),"missing measure")
    return found


def plot(rows):
    data = observations(rows)
    tags,desc = [],[]
    title = "Six vCPU threads on three cores compared with six"

    def label(x,y,s,css="small"):
        tags.append(f'<text x="{x:.2f}" y="{y}" class="{css}">{s}</text>')

    def point(x,y,poll):
        if poll:
            tags.append(f'<path d="M{x:.2f} {y-6}l6 6-6 6-6-6z" class="right"/>')
        else:
            tags.append(f'<circle cx="{x:.2f}" cy="{y}" r="5" class="left"/>')

    def fmt(x,pct):
        return (f"{x:+.1f}%" if pct else f"{x:+.3f}").replace("-","−")

    label(440,26,title,"title")
    point(344,48,False)
    label(386,53,"Default","num left")
    point(457,48,True)
    label(507,53,"idle=poll","num right")
    for x,(k,op,unit),head in zip((68,503),PANELS,
            ("Change in time on PostgreSQL, %","Change in saving, µs per call"),strict=True):
        pct = unit=="percent"
        d,p = (data[k,mode+"_"+op] for mode in "DP")
        ticks = axis(d+p+(20,) if pct else d+p if any(d+p) else (-.01,.01))
        def pos(t):
            return x+334*(t-ticks[0])/(ticks[-1]-ticks[0])
        label(x+167,83,head,"num")
        for t in ticks:
            css = "grid" if t else "zero"
            tags.append(f'<path d="M{pos(t):.2f} 102v195" class="{css}"/>')
            label(pos(t),319,f"{t:g}".replace("-","−"))
        note = []
        for i,(a,b) in enumerate(zip(d,p,strict=True)):
            y = 119+i*32
            label(x-36,y+5,i+1)
            tags.append(f'<path d="M{pos(a):.2f} {y-4}L{pos(b):.2f} {y+4}" class="zero"/>')
            point(pos(a),y-4,False)
            point(pos(b),y+4,True)
            note.append(f"{i+1}. Default {fmt(a,pct)}, poll {fmt(b,pct)}")
        label(x+68,359,"Mean")
        label(x+152,359,fmt(fmean(d),pct),"num left")
        label(x+251,359,fmt(fmean(p),pct),"num right")
        desc.append(head+". "+". ".join(note))
    return (HEADER.format(title=title,desc=". ".join(desc)+".")+
            "\n"+"\n".join(tags)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    with (HERE/"tables/estimates.csv").open(newline="",encoding="ascii") as f:
        result = plot(csv.DictReader(f))
    if args.out:
        with args.out.open("xb") as f:
            f.write(result)
    else:
        require(result==(HERE/"cores.svg").read_bytes(),"saved plot")
        print("Matched four comparisons on six schedules.")
