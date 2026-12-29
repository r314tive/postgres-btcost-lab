"""Plot each boot pair separately. Read the six estimates from each CSV file."""
from argparse import ArgumentParser
from math import floor,ceil,log10
from pathlib import Path
import csv

from boot_pairs import GAP,SCATTER,HERE,require
from estimate import mean

HEADER = """<svg xmlns="http://www.w3.org/2000/svg" width="840" height="394" viewBox="0 0 840 394" role="img" aria-labelledby="name detail">
<title id="name">Four readers on six virtual CPUs, in six pairs of boots</title>
<desc id="detail">{desc}</desc>
<style>
text{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}}
.head{{font-size:18px;font-weight:625}}.foot{{font-weight:600}}.note{{fill:#4a6066;font-size:14px}}
.bg{{fill:white}}.grid{{stroke:#dbe4e5;stroke-width:1}}.zero{{stroke:#708487;stroke-width:1.3}}
.link{{stroke:#879c9f;stroke-width:1.65}}.d{{fill:#345f95}}.p{{fill:#a43f21}}
@media (prefers-color-scheme:dark) {{
text{{fill:#e2ebec}}.note{{fill:#b5c4c6}}.bg{{fill:#101519}}.grid{{stroke:#2e4144}}
.zero,.link{{stroke:#91a5a8}}.d{{fill:#94c5ff}}.p{{fill:#ffb390}}}}
</style>
<rect width="840" height="394" class="bg"/>"""


def metrics(folder):
    result = {}
    for mode in ("default","poll"):
        with (folder/mode/"estimates.csv").open(newline="",encoding="ascii") as f:
            for r in csv.DictReader(f):
                key = tuple(r[k] for k in ("test","group","mix","metric"))
                if key in (GAP,SCATTER):
                    values = tuple(float(r["r"+str(i)]) for i in range(1,7))
                    require(abs(mean(values)-float(r["value"]))<2e-8,"mean")
                    require((mode,key) not in result,"duplicate measure")
                    result[mode,key] = values
    require(len(result)==4,"figure data")
    return result


def axis(xs):
    a,b = min(0,*xs),max(0,*xs)
    require(a<b,"empty scale")
    unit = 10.**floor(log10((b-a)/4))
    step = next(s*unit for s in (1,2,2.5,5,10) if (b-a)<=s*unit*5)
    low,high = floor(a/step),ceil(b/step)
    return [i*step for i in range(low,high+1)]


def plot(data):
    parts,desc = [],[]
    def label(x,y,s,cls="note"):
        parts.append(f'<text x="{x:.2f}" y="{y}" class="{cls}">{s}</text>')
    def symbol(x,y,m):
        if m=="default":
            parts.append(f'<circle cx="{x:.2f}" cy="{y}" r="5" class="d"/>')
        else:
            parts.append(f'<path d="M{x:.2f} {y-6}l6 6-6 6-6-6z" class="p"/>')
    symbol(267,24,"default")
    label(307,29,"Default","foot")
    symbol(388,24,"poll")
    label(436,29,"idle=poll","foot")
    label(553,29,"µs per call")
    for x,k,title,note in ((62,GAP,"Moving the backends","Extra time on unmodified PostgreSQL"),
                           (477,SCATTER,"Repeating the comparison","Disagreement between the two orders")):
        d,p = (data[m,k] for m in ("default","poll"))
        ticks = axis(d+p)
        def pos(t):
            return x+322*(t-ticks[0])/(ticks[-1]-ticks[0])
        label(x+161,66,title,"head")
        label(x+161,89,note)
        for t in ticks:
            fmt = f"{t:g}".replace("-","−")
            style = "grid" if t else "zero"
            parts.append(f'<path d="M{pos(t):.2f} 110v204" class="{style}"/>')
            label(pos(t),335,fmt)
        for j,(a,b) in enumerate(zip(d,p)):
            y = 127+34*j
            label(x-29,y+5,j+1)
            parts.append(f'<path d="M{pos(a):.2f} {y-3}L{pos(b):.2f} {y+3}" class="link"/>')
            symbol(pos(a),y-3,"default")
            symbol(pos(b),y+3,"poll")
        label(x+161,373,f"Mean   {mean(d):.2f}  →  {mean(p):.2f}".replace("-","−"),"foot")
        desc.append(title+". "+". ".join(f"{i}. {a:.2f} to {b:.2f}"
                                          for i,(a,b) in enumerate(zip(d,p),1)))
    return (HEADER.format(desc=". ".join(desc)+".")+"\n"+"\n".join(parts)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    drawing = plot(metrics(HERE/"tables"))
    if args.out:
        with args.out.open("xb") as f:
            f.write(drawing)
    else:
        require(drawing==(HERE/"boots.svg").read_bytes(),"drawing changed")
        print("Matched the twelve boot measurements in each panel")
