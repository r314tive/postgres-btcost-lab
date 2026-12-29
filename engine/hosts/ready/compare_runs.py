"""Place two independently verified results side by side. No paired inference."""
from csv import DictReader
from hashlib import sha256
from html import escape
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json
import math
import os
import subprocess as sp
import sys

MIXES = ("even","packed")
NAMES = ("First","Second")
LIMIT = 270*1024**2


def require(ok,why):
    if not ok:
        raise ValueError(why)


def checked(name,path,reader):
    print("Checking",name.lower(),"run",flush=True)
    require(path.is_file() and path.stat().st_size<=LIMIT,"expected a results ZIP")
    with path.open("rb") as file:
        data = file.read(LIMIT+1)
    require(len(data)<=LIMIT,"archive size")
    stamp = sha256(data).hexdigest()
    with TemporaryDirectory() as work:
        copy = Path(work)/"sample.zip"
        copy.write_bytes(data)
        cmd = [sys.executable,"-I","-B","-X","utf8",reader,"--check",copy]
        output = sp.check_output(cmd).decode()
        require(stamp+"  sample.zip" in output.splitlines(),"archive hash")
    print(name,stamp,flush=True)
    with ZipFile(BytesIO(data)) as z:
        def table(file,fields):
            records = list(DictReader(StringIO(z.read("tables/"+file+".csv").decode("utf8"))))
            rows = {tuple(r[k] for k in fields):r for r in records}
            require(len(rows)==len(records)>0,"table keys")
            return rows

        def get(file):
            return json.loads(z.read("samples/check/"+file+".json"))

        measured = {sha256(z.read(f"samples/{i}/{t}{i}.tar.gz")).hexdigest()
                    for i in range(1,7) for t in "ty"}
        return dict(stamp=stamp,host=get("machine"),bins=get("binaries"),measured=measured,
                    paths=z.read("tables/paths.csv"),
                    times=table("estimates",("test","group","mix","metric")),
                    pct=table("percent",("layout","mix","measure")),
                    training=table("training",("layout","mix","build")))


def compare(first,second):
    require(first["paths"]==second["paths"],"different index paths")
    require(len(first["measured"]|second["measured"])==24,"reused measurements")
    a,b = first["bins"],second["bins"]
    require(len(a)==10 and a.keys()==b.keys(),"program list")
    return sorted(k for k in a if a[k]!=b[k])


def row(run,group,mix,metric):
    section = "rotation" if group=="elapsed" else "pgbench" if group=="select1" else "placement"
    return run["times"][section,group,mix,metric]


def n(x,d=3,signed=True):
    return format(float(x),("+" if signed else "")+"."+str(d)+"f").replace("-","−")


def observations(r):
    values = tuple(float(r["r"+str(i)]) for i in range(1,7))
    require(abs(sum(values)/6-float(r["value"]))<2e-8,"schedule mean")
    return values


def confirm(runs):
    for run in runs:
        for mix in MIXES:
            for layout in ("wide","together"):
                a,b,c = (observations(row(run,layout,mix,k)) for k in ("native","kfixed","stock"))
                require(all(abs(x-y-z)<2e-8 for x,y,z in zip(a,b,c,strict=True)),"saving")
            a,b,c = (observations(row(run,"elapsed",mix,k)) for k in ("gross","cost","net"))
            require(all(abs(x-y-z)<2e-8 for x,y,z in zip(a,b,c,strict=True)),"replay")


def scale(values):
    lo,hi = min(0,*values),max(0,*values)
    spacing = (hi-lo)/5 or 1
    base = 10**math.floor(math.log10(spacing))
    step = next(m*base for m in (1,2,2.5,5,10) if m*base>=spacing)
    start,stop = math.floor(lo/step),math.ceil(hi/step)
    if start==stop:
        start,stop = -1,1
    return tuple(i*step for i in range(start,stop+1))


def plot(runs):
    rows = [(mix,i,row(run,"wide",mix,"stock")) for mix in MIXES for i,run in enumerate(runs)]
    ticks = scale([v for _,_,r in rows for v in observations(r)])

    def x(v):
        return 132+480*(float(v)-ticks[0])/(ticks[-1]-ticks[0])

    parts = ['<svg role="img" aria-labelledby="graph" viewBox="0 0 700 222">',
             '<title id="graph">Savings including the decision in each of six schedules, '
             'then their mean. The numbers are in the table below.</title>']
    for tick in ticks:
        u = x(tick)
        style = "axis" if tick==0 else "grid"
        parts.append(f'<path class="{style}" d="M{u:.2f} 10V185"/>')
        label = f"{tick:g}".replace("-","−")
        parts.append(f'<text x="{u:.2f}" y="209" text-anchor="middle">{label}</text>')
    for i,(mix,k,r) in enumerate(rows):
        y = 28+i*43+(10 if i>=2 else 0)
        parts.append(f'<text x="0" y="{y+5}">{mix.title()} · {NAMES[k]}</text>')
        parts.append(f'<g class="run{k}">')
        for j,v in enumerate(observations(r)):
            parts.append(f'<circle cx="{x(v):.2f}" cy="{y-13+j*4}" r="2.8"/>')
        u = x(r["value"])
        parts.append(f'<path d="M{u:.2f} {y+10}l4 4-4 4-4-4z"/></g>')
        parts.append(f'<text x="697" y="{y+5}" text-anchor="end">{n(r["value"])}</text>')
    return "".join(parts)+"</svg>"


def grid(titles,rows):
    out = ["<table><thead><tr>"]
    out += [f'<th scope="col">{s}</th>' for s in titles]
    out.append("</tr></thead><tbody>")
    for title,*items in rows:
        require(len(items)==len(titles)-1,"grid columns")
        out.append(f'<tr><th scope="row">{title}</th>')
        out.extend(f'<td data-label="{label}">{s}</td>' for label,s in zip(titles[1:],items,strict=True))
        out.append("</tr>")
    return "".join(out)+"</tbody></table>"


def summary(runs,layout):
    def group():
        for mix in MIXES:
            for label,run in zip(NAMES,runs,strict=True):
                a,b,c,d = [row(run,layout,mix,k) for k in ("native","kfixed","stock","rule")]
                pct = run["pct"][layout,mix,"stock"]["percent"]
                limits = n(c["value_lo"])+", "+n(c["value_hi"])
                wins = sum(v>0 for v in observations(c))
                yield (mix.title()+" · "+label,n(a["value"],signed=False),n(b["value"],signed=False),
                       "<b>"+n(c["value"])+"</b><small>["+limits+"]</small>",
                       n(pct,2)+"%",f"{wins}/6",n(d["value"]))
    return grid(("Mix · run","Stock","Live","Saved","Saved %","Wins","Same allocator"),group())


def metrics(runs):
    groups = (("Four clients, each with its backend","together","even","native"),
              ("Four, backends moved","across","even","native"),
              ("Added time, four clients","cross4","even","native"),
              ("Added time, one client","split1","even","native"),
              ("Added time, pgbench SELECT 1","select1","both","gap"),
              ("Disagreement, three on six CPUs","three","difference","scatter_B"),
              ("Disagreement, four on six CPUs","wide","difference","scatter_B"),
              ("Four on six, original statement","wide","difference","scatter_A"),
              ("Disagreement, four fixed pairs","together","difference","scatter_B"))
    return grid(("µs per call",*NAMES),[(title,*(n(row(r,g,m,k)["value"],signed=k=="gap" or
                g in ("cross4","split1")) for r in runs)) for title,g,m,k in groups])


def prices(runs):
    rows = []
    for m in MIXES:
        for label,run in zip(NAMES,runs,strict=True):
            rows.append([m.title()+" · "+label]+[n(row(run,"elapsed",m,k)["value"])
                        for k in ("gross","cost","net","control","within")])
    return grid(("Mix · run","Replay saving","Choice cost","Net","Control","Live build"),rows)


def per_schedule(runs):
    rows = []
    for m in MIXES:
        for label,run in zip(NAMES,runs,strict=True):
            rows.append([m.title()+" · "+label]+[n(v) for v in observations(row(run,"wide",m,"stock"))])
    return grid(("Mix · run","1","2","3","4","5","6"),rows)


def fit(runs):
    rows = []
    for m in MIXES:
        for label,run in zip(NAMES,runs,strict=True):
            a,b = (run["training"]["wide",m,k] for k in ("kfixed","kplus"))
            rows.append([m.title()+" · "+label,n(a["seconds_after"],2),n(b["seconds_before"],2),
                         n(b["charge_s"],2,False),n(b["seconds_after"],2)])
    return grid(("Mix · run","Thresholds","Table","Fit cost","Table after fit"),rows)


def machines(runs):
    def name(run):
        h = run["host"]
        return (escape(h["kind"])+" · Linux "+escape(h["kernel"])+
                "<br>CPUs "+", ".join(map(str,h["cpus"]))+" · idle "+escape(h["idle"]))
    return grid(("Run","Operator label and system","ZIP SHA-256"),[
                (label,name(r),"<code>"+r["stamp"]+"</code>") for label,r in zip(NAMES,runs,strict=True)])


STYLE = """
:root{color-scheme:light dark;--paper:#fff;--ink:#1d252c;--soft:#51616d;--faint:#d7e0e6;
--first:#225d98;--second:#9d3e1f}
@media(prefers-color-scheme:dark){:root{--paper:#11181f;--ink:#e7edf4;--soft:#aec1cf;
--faint:#34404c;--first:#89c5ff;--second:#ffae8b}}
*{box-sizing:border-box}
body{margin:0 auto;width:min(95%,860px);padding:2em .5em 5em;color:var(--ink);
background:var(--paper);font:16px/1.53 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2{line-height:1.2;font-weight:625;margin:1.6em 0 .45em}
h1{font-size:clamp(1.7rem,4vw,2.1rem);margin:.25em 0} h2{font-size:1.25rem}
p{margin:.65em 0;max-width:76ch;overflow-wrap:anywhere}p.sub,small{color:var(--soft)}
svg{width:100%;margin:1em 0 .15em;display:block}
text{fill:var(--ink);font:14px system-ui,sans-serif;font-variant-numeric:tabular-nums}
.axis{stroke:var(--soft);stroke-width:1.1}.grid{stroke:var(--faint)}.run0{fill:var(--first)}
.run1{fill:var(--second)}circle{opacity:.68}
table{width:100%;border-collapse:collapse;font-size:.92em;margin:1em 0}
th,td{text-align:right;border-bottom:1px solid var(--faint);padding:.52em .38em}
th{font-weight:550}th:first-child{text-align:left;padding-left:0}td:last-child{padding-right:0}
thead th{font-size:.96em;color:var(--soft)}
code{max-width:35ch;overflow-wrap:anywhere;display:inline-block;font-size:.94em}
small{display:block;font-size:.88em}summary{cursor:pointer;padding:.25em 0;font-weight:550}
details{margin-top:.65em}
@media(max-width:735px){
body{font-size:15px}table,tbody,tr,th,td{display:block}
thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(100%)}
th,td{padding:.24em 0;border:0}tr{padding:.4em 0;border-bottom:1px solid var(--faint)}
td::before{content:attr(data-label);float:left;color:var(--soft);margin-right:1em;text-align:left}
td{overflow:auto}code{max-width:100%}}
@media(max-width:550px){svg,p.legend{display:none}}
@media print{body{width:100%;padding:0;font-size:10pt}table,svg,tr{break-inside:avoid}
h2{break-after:avoid}summary{display:none}details:not([open]){display:none}}
"""


def render(first,second):
    runs = first,second
    changed = compare(*runs)
    confirm(runs)
    info = ("All ten program hashes match." if not changed else
            "Different program hashes for "+", ".join(escape(k) for k in changed)+".")
    labels = "<br>".join(f'{key} · {escape(r["host"]["kind"])} · {escape(r["host"]["kernel"])} · {r["stamp"][:10]}'
                          for key,r in zip(NAMES,runs,strict=True))
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Four readers on Linux</title><style>{STYLE}</style>
<body><main>
<h1>Four readers on Linux</h1>
<p class="sub">{labels}</p>
<p>The same twelve update histories and the same index paths. {info}
Each run has six schedules on one system. Side by side, these runs can't
isolate the cost of virtualization.</p>
<h2>How much did the choice save?</h2>
<p>Times are in µs per completed call. I timed 960 warm lookups up to the last reply
and divided by 960.
A positive number means the rule finished sooner than unmodified PostgreSQL.
It includes the decision, discarded work and any fallback.</p>
<p>Even gives each reader 60 calls on key 7. Packed gives one reader
all 240. The other 720 calls use key 8. All six CPUs are available to
the four clients and their backends.</p>
{plot(runs)}
<p class="sub legend">µs saved per completed call. Each dot is one schedule.
The diamond and the number on the right give the mean.</p>
{summary(runs,"wide")}
<p class="sub">Brackets show 95% resampling intervals over six schedules
within a run. Wins count positive schedules. The last column changes
the baseline to the same batch allocator.</p>
<details><summary>All six schedules</summary>{per_schedule(runs)}</details>
<h2>What did the decision cost?</h2>
<p>On a diagnostic build I could replay the answer. I subtract the cost of
choosing over replay once to get the net saving in µs. The control repeats
the live choice under two labels. The last column compares the original
statement with the choice on the live build, on the same connection.</p>
{prices(runs)}
<p class="sub">These rotations used separate calls. The savings in the first
table already include the decision.</p>
<h2>What changes with the CPU assignment?</h2>
<p>First I keep each client and backend on the same CPU. Then I move each
backend to the next CPU. The first four comparisons use Even and unmodified
PostgreSQL. The pgbench check uses one client and no index.</p>
{metrics(runs)}
<p class="sub">Disagreement is the mean absolute difference between two
orders in how much more I saved on Packed than on Even. I used the same
allocator on both builds.</p>
<details><summary>Savings with four fixed client and backend pairs</summary>
{summary(runs,"together")}</details>
<details><summary>What if I fit a table for 100 million calls?</summary>
<p>Seconds saved at the measured rates on six shared CPUs. I charge the
earlier training run once to the fitted table. Both indexes already exist.</p>{fit(runs)}</details>
<h2>Which runs?</h2>{machines(runs)}
<p class="sub">Each ZIP passed the controls and a replay of the analysis on
212,336,640 measured Workbench calls. The operator supplied the environment
label. A check for conflicting VM hints can't certify a direct boot.</p>
</main></body></html>
"""


def main():
    require(__debug__ and sys.flags.isolated and len(sys.argv)==4,"use via the application")
    os.umask(0o077)
    first,second,target = map(Path,sys.argv[1:])
    require(not first.samefile(second),"use two different runs")
    require(target.suffix.lower()==".html" and not target.exists() and not target.is_symlink(),
            "choose a new .html file")
    reader = Path(__file__).with_name("keep.py")
    page = render(checked("First",first,reader),checked("Second",second,reader))
    with target.open("xb") as f:
        f.write(page.encode("utf8"))
    print("Open",target)


if __name__=="__main__":
    main()
