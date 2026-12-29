"""Plot observed times with both ends of each socket together or apart."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
from statistics import mean
import csv
import math

HERE = Path(__file__).resolve().parent


def read(folder):
    with (folder/"rates.csv").open(newline="",encoding="utf-8") as file:
        rows = [r for r in csv.DictReader(file) if r["build"]=="native" and r["readers"]=="4"]
    for s,label in (("result","No table"),("lookup","Index scan")):
        for window in (1,8):
            def rate(policy):
                r = [x for x in rows if x["statement"]==s and x["window"]==str(window)
                     and x["policy"]==policy]
                if sorted(x["mode"] for x in r)!=["even","packed"]:
                    raise ValueError("two mixes")
                return mean(float(x["elapsed"]) for x in r)
            yield label,window,rate("together"),rate("across")


def plot(data):
    high = max(t for _,_,x,y in data for t in (x,y))
    limit = max(5,math.ceil(high/5)*5)
    desc = ". ".join(f"{label}, window {n}, together {a:.2f}, across {b:.2f}"
                     for label,n,a,b in data)
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="340" viewBox="0 0 840 340" role="img" aria-labelledby="name description">
<title id="name">Four connections on the same four guest CPUs</title>
<desc id="description">'''+escape(desc)+'''. Microseconds per completed call on unmodified PostgreSQL.</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}
.head{font-weight:620;font-size:19px}.note{font-size:14px;fill:#4a6066}.bg{fill:white}
text.num{paint-order:stroke;stroke:white;stroke-width:4px;stroke-linejoin:round}
.num{font-weight:600}.t{fill:#116664}.a{fill:#a43f21}
.grid{stroke:#dbe4e5;stroke-width:1}.line{stroke:#82999c;stroke-width:1.75}
@media (prefers-color-scheme:dark) {
text{fill:#e2ebec}text.num{stroke:#101519}.note{fill:#b5c4c6}.bg{fill:#101519}.t{fill:#8ed5d4}.a{fill:#ffb390}
.grid{stroke:#2e4144}.line{stroke:#8da0a3}}
</style>
<rect width="840" height="340" class="bg"/>''']
    def text(x,y,value,style="note",anchor="middle"):
        out.append(f'<text x="{x:.2f}" y="{y}" class="{style}" style="text-anchor:{anchor}">'
                   f'{escape(str(value))}</text>')
    def symbol(x,y,across):
        if across:
            out.append(f'<rect x="{x-5:.2f}" y="{y-5}" width="10" height="10" class="a"/>')
        else:
            out.append(f'<circle cx="{x:.2f}" cy="{y}" r="5" class="t"/>')
    def axis(t):
        return 231+440*t/limit
    text(420,29,"Four connections on the same four guest CPUs","head")
    text(420,53,"Unmodified PostgreSQL. Time to the last reply divided by 960, in µs per completed call.")
    symbol(300,83,False)
    text(314,88,"Together","num t","start")
    symbol(457,83,True)
    text(471,88,"Across","num a","start")
    text(16,123,"Statement","note","start")
    text(136,123,"Window")
    text(781,123,"Difference")
    for tick in range(0,limit+1,5):
        x = axis(tick)
        text(x,123,tick)
        out.append(f'<path class="grid" d="M{x:.2f} 132v157"/>')
    for j,(label,window,a,b) in enumerate(data):
        y = 152+37*j+8*(j//2)
        text(16,y+5,label,"num","start")
        text(136,y+5,window,"num")
        out.append(f'<path class="line" d="M{axis(a):.2f} {y}H{axis(b):.2f}"/>')
        for other,value in enumerate((a,b)):
            x = axis(value)
            symbol(x,y,other)
            left = bool(other)==(b<a)
            text(x-11 if left else x+11,y+5,f"{value:.2f}","num "+("a" if other else "t"),
                 "end" if left else "start")
        text(781,y+5,f"{b-a:+.2f}".replace("-","−"),"num")
    text(420,320,"The client reads replies after sending one or eight calls. Each call has its own Sync.")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    body = plot(list(read(HERE/"tables")))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"windows.svg").read_bytes():
        raise SystemExit("different figure")
