"""Show B minus D before and after the two labels exchange positions."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import csv
import math

HERE = Path(__file__).resolve().parent
HEADS = {"kfixed":"Two thresholds","native":"Unmodified PostgreSQL"}


def read(path):
    data = {}
    with path.open(encoding="utf-8",newline="") as file:
        for r in csv.DictReader(file):
            key = b,a = r["build"],r["comparison"]
            if b not in HEADS or a not in ("x","y") or r["mode"]!="packed":
                continue
            seq = tuple(float(r["e"+str(i)]) for i in range(1,7))
            v = float(r["value"])
            if key in data or not all(map(math.isfinite,(*seq,v))) or abs(math.fsum(seq)/6-v)>1e-6:
                raise ValueError(key)
            data[key] = (*seq,v)
    if len(data)!=4:
        raise ValueError("need both orders on both servers")
    return data


def signed(v):
    if abs(v)<.005:
        return "0.00"
    return f"{v:+.2f}".replace("-","−")


def plot(data):
    title = "I let B and D trade places"
    subtitle = "B minus D on Packed, in µs per completed call. Both run the same statement. Negative means B was faster."
    limit = max(.25,math.ceil(4*max(abs(v) for seq in data.values() for v in seq))/4)
    description = [subtitle]
    for b,name in HEADS.items():
        description.append(name+". Original and swapped in each of six runs, then the mean.")
        for x,y in zip(data[b,"x"],data[b,"y"]):
            description.append(f"{signed(x)} to {signed(y)}.")
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="367" viewBox="0 0 840 367" role="img" aria-labelledby="name detail">
<title id="name">'''+title+'''</title>
<desc id="detail">'''+escape(" ".join(description))+'''</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}
.title{font-size:19px;font-weight:620}.head{font-size:16px;font-weight:600}.note{font-size:14px;fill:#4a6066}
.bg{fill:white}.avg{font-weight:650}.original{fill:#116664}.swapped{fill:#a43f21}
.rule{stroke:#dbe4e5;stroke-width:1}.zero,.join{stroke:#82989b;stroke-width:1.3}.join{stroke-width:2}
@media (prefers-color-scheme:dark) {
text{fill:#e2ebec}.note{fill:#b5c4c6}.bg{fill:#101519}.original{fill:#8ed5d4}.swapped{fill:#ffb390}
.zero,.join{stroke:#8da0a3}.rule{stroke:#345056}}
</style>
<rect width="840" height="367" class="bg"/>''']

    def label(x,y,s,style="note"):
        out.append(f'<text x="{x}" y="{y}" class="{style}">{escape(str(s))}</text>')

    label(420,26,title,"title")
    label(420,50,subtitle)
    label(37,115,"Run")
    out.append('<path class="rule" d="M12 286h816 M446 77v247"/>')
    for i in range(7):
        label(37,144+25*i+(12 if i==6 else 0),i+1 if i<6 else "Mean","avg" if i==6 else "note")
    for j,(b,name) in enumerate(HEADS.items()):
        x = 254+j*384
        label(x,82,name,"head")
        label(x-135,115,"Original","note original")
        label(x+135,115,"Swapped","note swapped")
        out.append(f'<circle cx="{x-175}" cy="110" r="4.5" class="original"/>')
        out.append(f'<rect x="{x+174}" y="106" width="8" height="8" class="swapped"/>')
        for d in (-1,0,1):
            cx = x+d*81
            label(cx,115,signed(d*limit) if d else "0")
            kind = "zero" if not d else "rule"
            out.append(f'<path class="{kind}" d="M{cx} 125v196"/>')
        for i,(a,c) in enumerate(zip(data[b,"x"],data[b,"y"])):
            y = 139+25*i+(12 if i==6 else 0)
            p,q = (x+v*81/limit for v in (a,c))
            out.append(f'<path class="join" d="M{p:.2f} {y}H{q:.2f}"/>')
            out.append(f'<circle cx="{p:.2f}" cy="{y}" r="5" class="original"/>')
            out.append(f'<rect x="{q-4:.2f}" y="{y-4}" width="8" height="8" class="swapped"/>')
            weight = "avg " if i==6 else ""
            label(x-135,y+5,signed(a),weight+"original")
            label(x+135,y+5,signed(c),weight+"swapped")
    label(420,349,"Four readers on six guest CPUs. One reader had all 240 calls on key 7.")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    body = plot(read(HERE/"tables/positions.csv"))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"swap.svg").read_bytes():
        raise SystemExit("different figure")
