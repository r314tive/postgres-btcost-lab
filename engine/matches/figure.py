"""Show paid differences on Packed with intervals over the six schedules."""
from argparse import ArgumentParser
import csv
from math import isfinite
from pathlib import Path
from statistics import fmean

from check_matches import UPDATES, ENTRIES, SETTINGS, HERE, require
from boot_plot import axis

HEADER = """<svg xmlns="http://www.w3.org/2000/svg" width="880" height="384" viewBox="0 0 880 384" role="img" aria-labelledby="name detail">
<title id="name">{title}</title>
<desc id="detail">{desc}</desc>
<style>
text{{font:15px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;text-anchor:middle}}
.title{{font-size:18px;font-weight:625}}.small{{fill:#465d65;font-size:14px}}.num{{font-weight:620}}
.paper{{fill:white}}.grid{{stroke:#dbe4e5;stroke-width:1}}.zero{{stroke:#708487;stroke-width:1.3}}
.left{{fill:#345f95}}.right{{fill:#a43f21}}.bar{{fill:none;stroke-width:1.9}}.bar.left{{stroke:#345f95}}.bar.right{{stroke:#a43f21}}
@media (prefers-color-scheme:dark) {{
text{{fill:#e2ebec}}.small{{fill:#c0d0d5}}.paper{{fill:#101519}}.grid{{stroke:#2e4144}}
.zero{{stroke:#91a5a8}}.bar.left{{stroke:#94c5ff}}.bar.right{{stroke:#ffb390}}
.left{{fill:#94c5ff}}.right{{fill:#ffb390}}}}
</style>
<rect width="880" height="384" class="paper"/>"""


def entries(u,limit):
    if limit:
        from analyze_column import COUNTS
        return COUNTS[u]
    return ENTRIES


def data(rows,limit):
    result = {}
    needed = {(u,n,s) for u in UPDATES for n in entries(u,limit) for s in SETTINGS}
    for r in rows:
        if r["setting"] not in SETTINGS or r["measure"]!="within" or r["mix"]!="packed":
            continue
        if limit:
            if r["contrast"]!="with-without":
                continue
            n = int(r["entries"])
        elif r["contrast"].isdigit():
            n = int(r["contrast"])
        else:
            continue
        key = int(r["updates"]),n,r["setting"]
        x,lo,hi = (float(r[k]) for k in ("us","us_lo","us_hi"))
        obs = [float(r[f"r{i}"]) for i in range(1,7)]
        require(all(map(isfinite,(x,lo,hi,*obs))) and lo<=x<=hi and
                abs(fmean(obs)-x)<1.1e-8,"estimate")
        require(key not in result,"duplicate observation")
        result[key] = x,lo,hi
    require(set(result)==needed,"unexpected cells")
    return result


def plot(values,limit):
    ticks = axis([x for row in values.values() for x in row])
    title = ("Change in saving when ANALYZE includes ver" if limit else
             "Time saved by choosing the index on each call")
    parts,desc = [],[]

    def y(x):
        return 277-176*(x-ticks[0])/(ticks[-1]-ticks[0])

    def label(x,h,s,css="small"):
        parts.append(f'<text x="{x}" y="{h:.2f}" class="{css}">{s}</text>')

    def point(x,h,mode):
        if mode:
            parts.append(f'<path d="M{x} {h-6:.2f}l6 6-6 6-6-6z" class="right"/>')
        else:
            parts.append(f'<circle cx="{x}" cy="{h:.2f}" r="5" class="left"/>')

    label(440,29,title,"title")
    point(356,50,0)
    label(398,55,"Default","num left")
    point(478,50,1)
    label(510,55,"Poll","num right")
    for start,u in zip((72,502),UPDATES):
        label(start+155,80,f"{u} updates on key 7","num")
        for tick in ticks:
            h,css = y(tick),"zero" if not tick else "grid"
            parts.append(f'<path d="M{start} {h:.2f}h310" class="{css}"/>')
            label(start-30,h+5,f"{tick:g}".replace("-","−"))
        seq = entries(u,limit)
        gap = 82 if limit else 120
        for j,n in enumerate(seq):
            center = int(start+155+gap*(j-(len(seq)-1)/2))
            label(center,307,n,"num")
            for mode,s in enumerate(SETTINGS):
                avg,lo,hi = values[u,n,s]
                x = center+(-9,9)[mode]
                css = ("left","right")[mode]
                bar = f"M{x-5} {y(lo):.2f}h10 M{x} {y(lo):.2f}V{y(hi):.2f} M{x-5} {y(hi):.2f}h10"
                parts.append(f'<path class="bar {css}" d="{bar}"/>')
                point(x,y(avg),mode)
                desc.append(f"{u} updates, {n} matches, {s} {avg:.3f}, interval {lo:.3f} to {hi:.3f}.")
    label(440,338,"Matching entries in the second index")
    label(440,364,"Packed   ·   µs per completed call   ·   Bars show 95% intervals over six schedules.")
    return (HEADER.format(title=title,desc=" ".join(desc))+"\n"+"\n".join(parts)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--limit",action="store_true",help="compare including ver with omitting it")
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    base = HERE/"limit" if args.limit else HERE
    with (base/"tables/estimates.csv").open(newline="",encoding="ascii") as f:
        values = data(csv.DictReader(f),args.limit)
        picture = plot(values,args.limit)
    if args.out:
        with args.out.open("xb") as f:
            f.write(picture)
    else:
        require(picture==(base/"entries.svg").read_bytes(),"saved plot")
        print("Matched",len(values),"means and intervals.")
