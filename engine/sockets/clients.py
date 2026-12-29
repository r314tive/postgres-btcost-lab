"""Plot three clocks for the same four connections."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import csv
import math

HERE = Path(__file__).resolve().parent
LAYOUTS = tuple((k,j,"poll" if j else "blocking") for k in (6,4) for j in (4,2,1,0))
COLUMNS = ("Wait to run","Disagreement","Elapsed")


def read(folder):
    def series(name,key,field,selector):
        out = {}
        with (folder/(name+".csv")).open(encoding="utf-8",newline="") as stream:
            for r in csv.DictReader(stream):
                if r[field]!=selector:
                    continue
                method,j = r["method"],int(r["clients"])
                if method=="blocking":
                    if j!=4:
                        raise ValueError("need four blocking clients")
                    j = 0
                point = int(r["cpus"]),j,method
                v = float(r[key])
                if point in out or not math.isfinite(v) or v<0:
                    raise ValueError(point)
                out[point] = v
        if set(out)!=set(LAYOUTS):
            raise ValueError("need the eight client settings")
        return [out[point] for point in LAYOUTS]
    return (series("stock","value","metric","queue"),
            series("interactions","g","comparison","choice"),
            series("stock","value","metric","elapsed"))


def draw(data):
    title = "Four connections, 960 calls"
    note = "Times in µs per completed call. Each column has its own scale, starting at zero."
    values = [title+".",note]
    for i,(k,j,method) in enumerate(LAYOUTS):
        cells = [f"{head} {col[i]:.2f}" for head,col in zip(COLUMNS,data)]
        values.append(f"{k} CPUs, {j or 4} clients, {method}. "+", ".join(cells)+".")
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="432" viewBox="0 0 840 432" role="img" aria-labelledby="name description">
<title id="name">'''+title+'''</title>
<desc id="description">'''+escape(" ".join(values))+'''</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}
.title{font-size:19px;font-weight:620}.head{font-size:16px;font-weight:600}.note{font-size:14px;fill:#4a6066}
.left{text-anchor:start}.num{text-anchor:end;font-weight:600}.bg{fill:white}
.wait{fill:#4b6c81}.spread{fill:#a43f21}.time{fill:#116664}.rule{stroke:#dbe4e5;stroke-width:1}
@media (prefers-color-scheme:dark) {
text{fill:#e2ebec}.note{fill:#b5c4c6}.bg{fill:#101519}
.wait{fill:#96bbd5}.spread{fill:#ffb390}.time{fill:#8ed5d4}.rule{stroke:#345056}}
</style>
<rect width="840" height="432" class="bg"/>''']

    def label(x,y,s,style="note"):
        out.append(f'<text x="{x}" y="{y}" class="{style}">{escape(str(s))}</text>')

    label(420,27,title,"title")
    label(420,51,note)
    label(35,86,"CPUs","head")
    label(76,86,"Clients","head left")
    for x,head in zip((297,507,717),COLUMNS):
        label(x,86,head,"head")
    for i,(k,j,method) in enumerate(LAYOUTS):
        y = 122+i*31+17*(i//4)
        if i%4==0:
            label(35,y+46,k,"head")
            out.append(f'<path class="rule" d="M12 {y-23}h816"/>')
            for x in (205,415,625):
                out.append(f'<path class="rule" d="M{x} {y-13}v110"/>')
        if not j:
            out.append(f'<path class="rule" d="M76 {y-20}h746" stroke-dasharray="3 4"/>')
        label(76,y,f"{j or 4}, {method}","left")
        for t,(series,style) in enumerate(zip(data,("wait","spread","time"))):
            x = 205+t*210
            v = series[i]
            w = 135*v/max(.001,max(series))
            out.append(f'<rect class="{style}" x="{x}" y="{y-11}" width="{w:.2f}" height="12"/>')
            label(x+190,y,f"{v:.2f}","num "+style)
    out.append('<path class="rule" d="M12 373h816"/>')
    label(420,396,"Wait and elapsed time use unmodified PostgreSQL. Wait is summed over clients and backends.")
    label(420,418,"Disagreement is the absolute difference between two estimates of the change in saving, averaged over histories.")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    body = draw(read(HERE/"tables"))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"clients.svg").read_bytes():
        raise SystemExit("different figure")
