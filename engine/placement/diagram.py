"""Show the paired, half-crossed and crossed connections with measured times."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import csv

HERE = Path(__file__).resolve().parent


def read(folder):
    with (folder/"placement.csv").open(encoding="utf-8",newline="") as file:
        by = {(r["first"],r["second"],r["metric"]):r for r in csv.DictReader(file)}
    a = by["across","together","elapsed"]
    h = by["half","together","elapsed"]
    if h["right"]!=a["right"]:
        raise ValueError("two different paired times")
    return [float(v) for v in (a["right"],h["left"],a["left"])]


def diagram(times):
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="344" viewBox="0 0 840 344" role="img" aria-labelledby="name description">
<title id="name">Four connections on the same four guest CPUs</title>
<desc id="description">Each column holds one client and one backend. Lines connect the two ends of each socket. Moving only the backends changes how many connections stay on one CPU.</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:16px;text-anchor:middle}
.title{font-size:19px;font-weight:625}.number{font-size:28px;font-weight:630;letter-spacing:-.7px}
.note{font-size:14px;fill:#485e64}.bg{fill:white}.cpu{fill:#eef3f4}.join{stroke:#116664}.cross{stroke:#ae481d}
.lane{font-size:13px;fill:#51666b}.letter{font-weight:620}.divider{stroke:#c5d5d5}
@media (prefers-color-scheme:dark){
text{fill:#edf2f2}.note,.lane{fill:#b5c5c6}.bg{fill:#101519}.cpu{fill:#1e3036}.join{stroke:#8ed5d4}.cross{stroke:#ffb390}.divider{stroke:#394b50}}
</style>
<rect class="bg" width="840" height="344"/>''']
    def text(x,y,value,style):
        out.append(f'<text x="{x}" y="{y}" class="{style}">{escape(value)}</text>')
    text(420,25,"One client and one PostgreSQL backend per guest CPU","title")
    text(420,49,"Clients above, backends below. Each line is a local connection.","note")
    for x in (280,560):
        out.append(f'<path class="divider" d="M{x} 72V292"/>')
    for j,(policy,slots) in enumerate((("Together",[0,1,2,3]),("Half",[0,1,3,2]),("Across",[1,2,3,0]))):
        mid = 140+j*280
        text(mid,88,policy,"title")
        def center(w):
            return mid-87+w*58
        for w in range(4):
            x = center(w)
            out.append(f'<rect class="cpu" x="{x-24}" y="119" width="48" height="120" rx="6"/>')
            text(x,112,f"CPU {w}","lane")
        for w,target in enumerate(slots):
            x,y = center(w),center(target)
            tone = "join" if w==target else "cross"
            path = f"M{x} 151C{x} 173 {y} 185 {y} 207"
            out.append(f'<path class="{tone}" d="{path}" fill="none" stroke-width="2.6" stroke-linecap="round"/>')
            text(x,144,"ABCD"[w],"letter")
            text(y,228,"abcd"[w],"letter")
        text(mid,280,f"{times[j]:.2f} µs","number")
    text(420,322,"Elapsed time per completed call, averaged over both mixes, four builds and six epochs.","note")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    body = diagram(read(HERE/"tables"))
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"placement.svg").read_bytes():
        raise SystemExit("different diagram")
