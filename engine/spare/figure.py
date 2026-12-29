"""Plot measured block times for both sides of the two placement tests."""
from argparse import ArgumentParser
from math import isfinite
from pathlib import Path
from statistics import fmean
import csv

from loads import POSITIONS,HERE,require
from boot_plot import axis

PANELS = (("One reader","one","apart"),("Four readers","together","half"))
BOOTS = tuple("j"+str(i) for i in range(1,9))
HEADER = """<svg xmlns="http://www.w3.org/2000/svg" width="884" height="376" viewBox="0 0 884 376" role="img" aria-labelledby="name detail">
<title id="name">Unmodified PostgreSQL on six guest CPUs, even mix</title>
<desc id="detail">{desc}</desc>
<style>
text{{font:15px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;text-anchor:middle}}
.title{{font-size:18px;font-weight:625}}.small{{fill:#465d65;font-size:14px}}.num{{font-weight:600}}
.paper{{fill:white}}.grid{{stroke:#dbe4e5;stroke-width:1}}.zero{{stroke:#708487;stroke-width:1.3}}
.same{{fill:#345f95}}.split{{fill:#a43f21}}.line{{stroke:#859699;stroke-width:1.6}}
@media (prefers-color-scheme:dark) {{
text{{fill:#e2ebec}}.small{{fill:#c0d0d5}}.paper{{fill:#101519}}.grid{{stroke:#2e4144}}
.zero,.line{{stroke:#91a5a8}}.same{{fill:#94c5ff}}.split{{fill:#ffb390}}}}
</style>
<rect width="884" height="376" class="paper"/>"""


def read(rows):
    by_key = {}
    for r in rows:
        if r["mode"]!="even" or r["layout"]=="across":
            continue
        key = r["stage"],r["layout"],r["position"]
        x = float(r["native"])
        require(key not in by_key and isfinite(x) and x>0 and int(r["blocks"])==24,"boot mean")
        by_key[key] = x
    require(len(by_key)==128,"expected 128 boot means")
    return {(layout,p):tuple(by_key[b,layout,p] for b in BOOTS)
            for _,a,z in PANELS for layout in (a,z) for p in POSITIONS}


def plot(values):
    parts,descriptions = [],[]
    def label(x,y,s,kind="small"):
        parts.append(f'<text x="{x:.2f}" y="{y}" class="{kind}">{s}</text>')
    def point(x,y,moved):
        if moved:
            parts.append(f'<path d="M{x:.2f} {y-6}l6 6-6 6-6-6z" class="split"/>')
        else:
            parts.append(f'<circle cx="{x:.2f}" cy="{y}" r="5" class="same"/>')
    for origin,(title,start,end) in zip((86,526),PANELS):
        def place(value):
            return origin+258*value/ticks[-1]
        ticks = axis([x for k in (start,end) for p in POSITIONS for x in values[k,p]])
        label(origin+129,29,title,"title")
        point(origin+29,54,False)
        label(origin+78,59,start.title(),"num")
        point(origin+151,54,True)
        label(origin+191,59,end.title(),"num")
        label(origin-45,89,"Loops")
        label(origin+308,89,"Added")
        for tick in ticks:
            kind = "grid" if tick else "zero"
            parts.append(f'<path d="M{place(tick):.2f} 100v196" class="{kind}"/>')
            label(place(tick),317,f"{tick:g}")
        for i,p in enumerate(POSITIONS):
            y = 123+50*i
            a,b = values[start,p],values[end,p]
            x0,x1 = place(fmean(a)),place(fmean(b))
            label(origin-45,y+5,p.title() if p.islower() else p,"num")
            parts.append(f'<path d="M{x0:.2f} {y-7}L{x1:.2f} {y+7}" class="line"/>')
            for seq,yy,cls in ((a,y-16,"same"),(b,y+16,"split")):
                for v in seq:
                    parts.append(f'<rect x="{place(v)-.85:.2f}" y="{yy-3}" width="1.7" height="6" class="{cls}" opacity=".44"/>')
            point(x0,y-7,False)
            point(x1,y+7,True)
            label(origin+308,y+5,f"{fmean(b)-fmean(a):+.2f}".replace("-","−"),"num")
            descriptions.append(f"{title}, {p}, {start} {fmean(a):.2f}, {end} {fmean(b):.2f}.")
    label(442,353,"µs per completed call   ·   Symbols show the means of eight boots. Ticks show individual boots and can overlap.")
    return (HEADER.format(desc=" ".join(descriptions))+"\n"+"\n".join(parts)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    with (HERE/"tables/boots.csv").open(newline="",encoding="ascii") as f:
        picture = plot(read(csv.DictReader(f)))
    if args.out:
        with args.out.open("xb") as f:
            f.write(picture)
    else:
        require(picture==(HERE/"positions.svg").read_bytes(),"saved plot")
        print("Matched the 128 boot means in positions.svg")
