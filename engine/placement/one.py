"""Plot the first even B block in Half, from the first timed cluster."""
from argparse import ArgumentParser
from pathlib import Path
import json
import tarfile

HERE = Path(__file__).resolve().parent
NAME = "results/t1/0000.json"


def read(raw):
    r = json.loads(raw)
    assert (r["build"],r["case"],r["rep"])==("native","long",0)
    assert r["wb"]["status"]=="passed"
    group, = (g for g in r["catalog"]["steps"]["place"]["groups"] if g["code"]==4)
    assert group["n"]==4 and group["calls"]==240
    block, = (b for b in group["blocks"] if b[:3]==[0,1,0])
    wall = block[5]
    rows = []
    for worker,w in zip(group["workers"],block[7:]):
        session = worker["sessions"][0]
        plan = session["plans"][1][0]["Plan"]
        assert plan["Node Type"]=="Index Scan" and plan["Index Name"]=="acct_u"
        assert w[3]==session["pid"] and w[0]==60 and 0<=w[1]<w[2]<=wall
        assert w[10:12]==[0,0] and w[12:14]==w[14:16]
        assert [w[12]]==worker["cpus"] and [w[13]]==worker["backend_cpus"]
        rows.append((w[12],w[13],w[1],w[2]))
    assert len(rows)==4
    return wall,rows


def figure(wall,rows):
    out = ['''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="340" viewBox="0 0 840 340" role="img" aria-labelledby="name description">
<title id="name">Four readers on unmodified PostgreSQL</title>
<desc id="description">Time from release to each reader's finish. The first two share a CPU with their own backend. The other two have exchanged backends. All four run the same query and mix.</desc>
<style>
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;fill:#162c33;font-size:17px;text-anchor:middle}
.title{font-size:21px;font-weight:625}.number{font-weight:620}.sub,.label{font-size:15px;fill:#455d63}
.label{font-size:14px}.bg{fill:white}.together{fill:#116664}.apart{fill:#ae481d}.line{stroke:#c5d5d5}
@media (prefers-color-scheme:dark){
text{fill:#edf2f2}.sub,.label{fill:#b5c5c6}.bg{fill:#101519}.together{fill:#8ed5d4}.apart{fill:#ffb390}.line{stroke:#394b50}}
</style>
<rect class="bg" width="840" height="340"/>''']
    def text(x,y,value,cls="number"):
        out.append(f'<text x="{x}" y="{y}" class="{cls}">{value}</text>')
    text(420,31,"Four readers on unmodified PostgreSQL","title")
    text(420,58,"Each reader made 240 calls, 60 of them on key 7. All four plan checks used acct_u.","sub")
    for x,label in ((48,"Reader"),(129,"Client CPU"),(225,"Backend CPU"),(771,"Finish")):
        text(x,98,label,"label")
    step = (wall+2_999_999)//3_000_000
    def where(ns):
        return 301+410*ns/(3_000_000*step)
    for i in range(4):
        x = where(i*step*1_000_000)
        out.append(f'<path class="line" d="M{x:.2f} 110V285"/>')
        text(f"{x:.2f}",98,f"{i*step} ms","label")
    for i,(client,backend,start,end) in enumerate(rows):
        y = 132+44*i
        text(48,y+6,"ABCD"[i])
        text(129,y+6,client)
        text(225,y+6,backend)
        shade = "together" if client==backend else "apart"
        x,width = where(start),where(end)-where(start)
        out.append(f'<rect class="{shade}" x="{x:.2f}" y="{y-9}" width="{width:.2f}" height="18" rx="3"/>')
        text(771,y+6,f"{end/1e6:.3f} ms")
    text(420,318,f"Time since release. The parent received the last reply after {wall/1e6:.3f} ms.","sub")
    return ("\n".join(out)+"\n</svg>\n").encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("run without -O")
    with tarfile.open(HERE/"runs.tar.gz","r:gz") as archive:
        wall,rows = read(archive.extractfile(NAME).read())
    print("Reader  Client CPU  Backend CPU  Start (ns)  Finish (ns)")
    for name,row in zip("ABCD",rows):
        print(name,*[f"{i:12d}" for i in row])
    print(f"Parent {wall} ns for 960 calls, {wall/960000:.6f} microseconds per completed call")
    body = figure(wall,rows)
    if args.out:
        with args.out.open("xb") as file:
            file.write(body)
    elif body!=(HERE/"one.svg").read_bytes():
        raise SystemExit("different figure")
