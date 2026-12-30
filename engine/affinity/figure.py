"""Plot three boots per schedule, in the same display order for all six schedules."""
from argparse import ArgumentParser
import csv
from math import isfinite
from pathlib import Path
from statistics import fmean

from check_host import HERE, SETTINGS, require
from boot_plot import axis

PANELS = (("wide_scatter_B","Disagreement between orders","Four readers on six CPUs"),
          ("cross4","Cost of moving the backends","Unmodified PostgreSQL on four CPUs"))
HEADER = """<svg xmlns="http://www.w3.org/2000/svg" width="880" height="402" viewBox="0 0 880 402" role="img" aria-labelledby="name detail">
<title id="name">Allowed processors for the six QEMU vCPU threads</title>
<desc id="detail">{desc}</desc>
<style>
text{{font:15px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;text-anchor:middle}}
.title{{font-size:18px;font-weight:625}}.small{{fill:#465d65;font-size:14px}}.num{{font-weight:620}}
.paper{{fill:white}}.grid{{stroke:#dbe4e5;stroke-width:1}}.zero{{stroke:#708487;stroke-width:1.3}}
.run{{fill:none;stroke:#859699;stroke-width:1.5}}.mark{{fill:#78898d}}
.left{{fill:#345f95}}.right{{fill:#a43f21}}.symbol{{stroke:white;stroke-width:1.5}}
@media (prefers-color-scheme:dark) {{
text{{fill:#e2ebec}}.small{{fill:#c0d0d5}}.paper{{fill:#101519}}.grid{{stroke:#2e4144}}
.zero,.run{{stroke:#91a5a8}}.mark{{fill:#91a5a8}}.symbol{{stroke:#101519}}
.left{{fill:#94c5ff}}.right{{fill:#ffb390}}}}
</style>
<rect width="880" height="402" class="paper"/>"""


def read(rows):
    data = {}
    wanted = [(k,s) for k,_,_ in PANELS for s in SETTINGS]
    for r in rows:
        key = r["metric"],r["setting"]
        if key in wanted:
            values = [float(r[f"r{i}"]) for i in range(1,7)]
            require(key not in data and all(map(isfinite,values)) and
                    abs(fmean(values)-float(r["value"]))<1.1e-8,"schedule values")
            data[key] = values
    require(set(data)==set(wanted),"missing setting")
    return data


def plot(data):
    parts,desc = [],[]

    def text(x,y,value,cls="small"):
        parts.append(f'<text x="{x}" y="{y}" class="{cls}">{value}</text>')

    for i,(k,title,detail) in enumerate(PANELS):
        start = 82+430*i
        color = ("left","right")[i]
        cols = [data[k,s] for s in SETTINGS]
        ticks = axis([x for col in cols for x in col])
        def pos(x):
            return 287-200*(x-ticks[0])/(ticks[-1]-ticks[0])
        text(start+150,30,title,"title")
        text(start+150,55,detail)
        desc.append(title+" in microseconds per completed call.")
        for t in ticks:
            y = f"{pos(t):.2f}"
            cls = "zero" if not t else "grid"
            text(start-30,f"{pos(t)+5:.2f}",f"{t:g}".replace("-","−"))
            parts.append(f'<path d="M{start-8} {y}h316" class="{cls}"/>')
        for seq in zip(*cols,strict=True):
            coords = [(start+150*j,pos(x)) for j,x in enumerate(seq)]
            line = " ".join(f"{x},{y:.2f}" for x,y in coords)
            parts.append(f'<polyline points="{line}" class="run" opacity=".8"/>')
            for x,y in coords:
                parts.append(f'<circle cx="{x}" cy="{y:.2f}" r="2.7" class="mark"/>')
        for j,s in enumerate(SETTINGS):
            x = start+150*j
            avg = fmean(cols[j])
            parts.append(f'<circle cx="{x}" cy="{pos(avg):.2f}" r="6" class="symbol {color}"/>')
            text(x,318,s,"num")
            text(x,343,f"{avg:.3f}".replace("-","−"),"num "+color)
            desc.append(f"{s} {avg:.3f}.")
    text(440,382,"µs per completed call   ·   Each line follows one schedule. The large dots and numbers show the means.")
    return (HEADER.format(desc=" ".join(desc))+"\n"+"\n".join(parts)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    require(__debug__,"run without -O")
    with (HERE/"tables/estimates.csv").open(newline="",encoding="ascii") as f:
        picture = plot(read(csv.DictReader(f)))
    if args.out:
        with args.out.open("xb") as f:
            f.write(picture)
    else:
        require(picture==(HERE/"threads.svg").read_bytes(),"saved plot")
        print("Matched the 36 boot measurements.")
