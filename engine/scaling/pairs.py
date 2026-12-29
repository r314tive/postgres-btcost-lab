"""Show each epoch at four readers, with the same four guest CPUs."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import math
import csv

HERE = Path(__file__).resolve().parent
HEADINGS = ("Four shared CPUs","One CPU per client and its backend")


def read(folder):
    with (folder/"interactions.csv").open(newline="",encoding="utf-8") as file:
        data = {r["policy"]:[float(r[f"e{i}"]) for i in range(1,7)]
                for r in csv.DictReader(file) if r["profile"]=="pin" and
                (r["base"],r["build"],r["arm"])==("kpool","kfixed","B")}
    return data["four"],data["paired"]


def number(x):
    return f"{x:+.2f}".replace("-","−")


def plot(series):
    bound = max(.5,math.ceil(1.3*max(abs(v) for row in series for v in row)*2)/2)
    values = ". ".join(k+" "+", ".join(map(number,row)) for k,row in zip(HEADINGS,series))
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="370" viewBox="0 0 840 370" role="img" aria-labelledby="name description">
<title id="name">Change in saving when one of four readers gets all calls on key 7</title>
<desc id="description">'''+escape(values)+'''. Values in microseconds per completed call.</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}
.head{font-weight:620;font-size:18px}.note{font-size:14px;fill:#4a6066}.bg{fill:white}
.num{font-weight:600}.up{fill:#116664}.down{fill:#a43f21}
.grid{stroke:#dbe4e5;stroke-width:1}.zero{stroke:#73898b;stroke-width:1.3}
@media (prefers-color-scheme:dark) {
text{fill:#e2ebec}.note{fill:#b5c4c6}.bg{fill:#101519}.up{fill:#8ed5d4}.down{fill:#ffb390}
.grid{stroke:#2e4144}.zero{stroke:#8da0a3}}
</style>
<rect width="840" height="370" class="bg"/>''']
    def text(x,y,value,style="note"):
        out.append(f'<text x="{x}" y="{y:.2f}" class="{style}">{escape(value)}</text>')
    text(420,26,"Change in time saved when one reader gets all 240 calls on key 7","head")
    text(420,49,"Four readers on four guest CPUs. Each dot is one run in both orders, in µs per completed call.")
    for j,(head,seq) in enumerate(zip(HEADINGS,series)):
        left = 54 + 399*j
        text(left+180,84,head,"head")
        for tick in (bound,0,-bound):
            y = 201-95*tick/bound
            style = "grid" if tick else "zero"
            out.append(f'<path class="{style}" d="M{left} {y}h360"/>')
            if not j:
                text(25,y+5,f"{tick:g}".replace("-","−"))
        for i,v in enumerate(seq):
            x = left+30+i*60
            y = 201-95*v/bound
            color = "up" if v>=0 else "down"
            out.append(f'<circle cx="{x}" cy="{y:.2f}" r="5" class="{color}"/>')
            text(x,y+(-12 if v>=0 else 21),number(v),"num "+color)
            text(x,318,str(i+1))
    text(420,353,"Positive values mean a larger saving with one busy reader. The clock includes the decision.")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    body = plot(read(HERE/"tables"))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"pairs.svg").read_bytes():
        raise SystemExit("different figure")
