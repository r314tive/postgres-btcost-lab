"""Two readings at each reader count. Rebuild the figure from the matched tables."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import csv
import math

HERE = Path(__file__).resolve().parent
CPUS = (2,4,6)
READERS = (1,2,3,4)


def read(folder):
    def series(file,key,**terms):
        with (folder/(file+".csv")).open(encoding="utf-8",newline="") as src:
            rows = [(int(r["cpus"]),int(r["readers"]),float(r[key]))
                    for r in csv.DictReader(src) if all(r[k]==v for k,v in terms.items())]
        if sorted((k,n) for k,n,v in rows)!=[(k,n) for k in CPUS for n in READERS]:
            raise ValueError("need all twelve settings once")
        if not all(math.isfinite(v) and v>=0 for k,n,v in rows):
            raise ValueError("invalid reading")
        return {(k,n):v for k,n,v in rows}
    return (series("stock","value",metric="queue"),
            series("interactions","mean_absolute",arm="B",pairs="all"))


def plot(data):
    title = "When does adding a reader make a difference?"
    heads = ("Time waiting to run on unmodified PostgreSQL",
             "Disagreement between the two orders on the change in saving")
    description = []
    for head,values in zip(heads,data):
        description.append(head+". One to four readers, in µs per completed call.")
        for k in CPUS:
            seq = ", ".join(f"{values[k,n]:.2f}" for n in READERS)
            description.append(f"{k} shared CPUs, {seq}.")
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="460" viewBox="0 0 840 460" role="img" aria-labelledby="name description">
<title id="name">'''+title+'''</title>
<desc id="description">'''+escape(" ".join(description))+'''</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:15px;text-anchor:middle}
.title{font-weight:620;font-size:19px}.head{font-size:16px;font-weight:600}.note{font-size:14px;fill:#4a6066}
.num{font-size:14px;font-weight:600}.bg{fill:white}.queue{fill:#116664}.spread{fill:#a43f21}
.rule{stroke:#94a9ac;stroke-width:1}.cut{stroke:#788f93;stroke-width:1.25;stroke-dasharray:3 4}
@media (prefers-color-scheme:dark) {
text{fill:#e2ebec}.note{fill:#b5c4c6}.bg{fill:#101519}.queue{fill:#8ed5d4}.spread{fill:#ffb390}
.rule{stroke:#668083}.cut{stroke:#a8babc}}
</style>
<rect width="840" height="460" class="bg"/>''']

    def label(x,y,s,style="note"):
        out.append(f'<text x="{x}" y="{y:.2f}" class="{style}">{escape(str(s))}</text>')

    label(420,27,title,"title")
    label(420,51,"Each reader has a client and a backend. To the right of each dashed line they outnumber the CPUs.")
    for j,k in enumerate(CPUS):
        label(148+272*j,84,f"{k} shared CPUs","head")
    for row,(head,values) in enumerate(zip(heads,data)):
        kind = ("queue","spread")[row]
        bottom = 219+148*row
        label(420,bottom-106,head,"head "+kind)
        scale = 77/max(.1,max(values.values()))
        for j,k in enumerate(CPUS):
            left = 28+272*j
            cut = left+60*(k//2)
            out.append(f'<path class="rule" d="M{left} {bottom}h240"/>')
            out.append(f'<path class="cut" d="M{cut} {bottom-95}v96"/>')
            for n in READERS:
                x = left+60*n-30
                v = values[k,n]
                h = v*scale
                out.append(f'<rect class="{kind}" x="{x-13}" y="{bottom-h:.2f}" width="26" height="{h:.2f}"/>')
                label(x,bottom-h-6,f"{v:.2f}","num "+kind)
                label(x,bottom+18,n)
    label(420,414,"Readers per block","head")
    label(420,441,"µs per completed call. Each row has its own scale. Queue times are summed across processes.")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    body = plot(read(HERE/"tables"))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"boundary.svg").read_bytes():
        raise SystemExit("different figure")
