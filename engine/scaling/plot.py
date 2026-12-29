"""The fixed-width figure for GitHub. All numbers are in interactions.csv."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import csv
import math

HERE = Path(__file__).resolve().parent


def signed(value):
    return f"{value:+.2f}".replace("-","−")


def primary(tables):
    with (tables/"interactions.csv").open(encoding="utf-8",newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["profile"]=="width" and
                (r["base"],r["build"],r["arm"])==("kpool","kfixed","B")]
    if [int(r["readers"]) for r in rows]!=[1,2,3,4,6,8,12]:
        raise ValueError("reader counts")
    return rows


def figure(tables):
    rows = primary(tables)
    ends = [float(r[k]) for r in rows for k in ("d_lo","d_hi","d")]
    maxabs = max(.01,*map(abs,ends))
    unit = 10**math.floor(math.log10(maxabs))
    limit = math.ceil(maxabs/unit)*unit
    left,right = 319,670
    def pos(x):
        return (left+right)/2+x*(right-left)/(2*limit)
    parts = ['''<svg xmlns="http://www.w3.org/2000/svg" width="800" height="438" viewBox="0 0 800 438" role="img" aria-labelledby="title desc">
<title id="title">Time saved by two thresholds over the original plan with the same batch allocator</title>
<desc id="desc">The first two columns give savings per completed call. The plot is packed minus even. Whiskers cover the central 95 percent of whole epoch draws.</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:16px;fill:#162c33;font-variant-numeric:tabular-nums}
.head{font-weight:620}.sub{fill:#4a6066;font-size:14px}.bg{fill:#fff}
.band{fill:#edf5f4}.grid{stroke:#dbe4e5;stroke-width:1}.zero{stroke:#73898b;stroke-width:1.3}
.ink{stroke:#165e67;fill:#165e67}.label{fill:#165e67;font-weight:600}
@media (prefers-color-scheme:dark){
text{fill:#e2ebec}.bg{fill:#101519}.sub{fill:#b5c4c6}.band{fill:#1b3032}
.grid{stroke:#2e4144}.zero{stroke:#8da0a3}.ink{stroke:#8ed5d4;fill:#8ed5d4}.label{fill:#8ed5d4}}
</style>
<rect width="800" height="438" class="bg"/>''']
    def text(x,y,value,style="",anchor="start"):
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="{style}">{escape(value)}</text>')
    text(18,30,"Time saved per completed call, µs","head")
    text(780,30,"Thresholds vs. original plan · same allocator","sub","end")
    text(18,72,"Readers","head")
    text(172,72,"Even","head","end")
    text(275,72,"Packed","head","end")
    text(497,72,"Packed − even","head","middle")
    text(780,72,"Change","head","end")
    parts.append('<rect x="4" y="215" width="792" height="42" rx="3" class="band"/>')
    for i in range(8):
        y = 89+42*i
        parts.append(f'<path d="M12 {y}H788" class="grid"/>')
    for x,kind in ((left,"grid"),(pos(0),"zero"),(right,"grid")):
        parts.append(f'<path d="M{x} 89V383" class="{kind}"/>')
    for i,r in enumerate(rows):
        y = 110+42*i
        style = "head" if i==3 else ""
        text(51,y+5,r["readers"],style,"middle")
        text(172,y+5,signed(float(r["even"])),style,"end")
        text(275,y+5,signed(float(r["packed"])),style,"end")
        text(780,y+5,signed(float(r["d"])),"label","end")
        lo,mid,hi = (pos(float(r[k])) for k in ("d_lo","d","d_hi"))
        parts.append(f'<g class="ink"><path stroke-width="2" d="M{lo:.2f} {y}H{hi:.2f}M{lo:.2f} {y-5}v10M{hi:.2f} {y-5}v10"/>'
                     f'<circle cx="{mid:.2f}" cy="{y}" r="4.3"/></g>')
    for x,v in ((left,-limit),(pos(0),0),(right,limit)):
        text(x,404,signed(v) if v else "0","sub","middle")
    text(18,427,"240 of 960 calls on key 7. Lines show 95% intervals from resampling six epochs.","sub")
    return ("\n".join(parts)+"\n</svg>\n").encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tables",type=Path,default=HERE/"tables")
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    body = figure(args.tables)
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"readers.svg").read_bytes():
        raise SystemExit("different plot")
