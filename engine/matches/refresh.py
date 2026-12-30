"""Vary the number of completed calls between ANALYZE runs. Standard library only."""
from argparse import ArgumentParser
import csv
from itertools import product
import json
from math import isfinite
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
COUNTS = {473:(124,125,128,129),715:(121,122,128,129)}
MIXES = ("packed","even","only7","only8")
STAGES = tuple(f"j{i}" for i in range(1,7))
BUILDS = ("native","kpool","kfixed","kknown")
FIELDS = ("original","native","live","within","against_stock","gross","cost","net")


def require(ok,why):
    if not ok:
        raise ValueError(why)


def read(path):
    with path.open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def indexed(rows,keys):
    data = {}
    for r in rows:
        k = (r["setting"],int(r["updates"]),int(r["entries"]),r["stats"],r["stage"],*(r[x] for x in keys))
        require(k not in data,"duplicate observation")
        data[k] = r
    return data


def prepare(prices,plans):
    local = {r["setting"] for r in prices}=={"local"}
    settings = ("local",) if local else ("default","poll")
    expected = {(s,u,n,z,t) for s,u,z,t in product(settings,COUNTS,("without","with"),STAGES)
                for n in COUNTS[u]}
    controls = {(s,u,n,z,"jcheck",b,"0") for s,(u,n),z,b in product(
        settings,((473,127),(715,130)),("without","with"),BUILDS)}
    data = indexed(prices,("mix",))
    raw = indexed(plans,("build","rep"))
    require(set(data)=={(*k,m) for k in expected for m in MIXES},"incomplete prices")
    require(set(raw)==controls|{(*k,b,i) for k in expected for b,i in product(BUILDS,("0","1"))},
            "incomplete plans")

    def row(s,u,n,z,t):
        key = s,u,n,z,t
        setup = [raw[(*key,b,i)] for b,i in product(BUILDS,("0","1"))]
        costs = [int(p["analyze_us"]) for p in setup]
        require(min(costs)>0,"ANALYZE times")
        ref = [p for p in setup if p["build"]=="kknown"]
        active = [p for p in setup if p["build"] in ("kfixed","kknown")]
        require(all(p["path"] in ("U","V") for p in active),"index")
        require(all(0<=int(p["open7"])<=int(p["live7"]) and int(p["live7"])>0 for p in ref),
                "decision counters")
        times = dict(fee=fmean(costs),paths=sorted({p["path"] for p in active}),
                     opened=sum(int(p["open7"]) for p in ref),calls=sum(int(p["live7"]) for p in ref))
        for mix in MIXES:
            r = data[(*key,mix)]
            q = {k:float(r[k]) for k in FIELDS}
            require(all(map(isfinite,q.values())) and min(q[k] for k in ("native","original","live"))>0,
                    "invalid time")
            charge = times["fee"]/100000
            for k,value in (("analyze",charge),("paid_live",q["live"]+charge),
                            ("paid_within",q["within"]-charge),("net",q["gross"]-q["cost"]),
                            ("against_stock",q["native"]-q["live"]),("within",q["original"]-q["live"])):
                require(abs(float(r[k])-value)<2e-8,"time accounting")
            times[mix] = q
        return times

    return {s:{u:{n:{z:[row(s,u,n,z,t) for t in STAGES] for z in ("without","with")}
                   for n in COUNTS[u]} for u in COUNTS} for s in settings}


def page(folder):
    data = prepare(read(folder/"prices.csv"),read(folder/"plans.csv"))
    encoded = json.dumps(data,separators=(",",":"),allow_nan=False)
    require("<" not in encoded and TEMPLATE.count("%%DATA%%")==1,"payload")
    return TEMPLATE.replace("%%DATA%%",encoded).encode()


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("--out",type=Path,help="new HTML file")
    cli.add_argument("--tables",type=Path,help="tables from check_limit.py --local")
    args = cli.parse_args()
    require(args.out or not args.tables,"use --out with --tables")
    content = page(args.tables or HERE/"limit/tables")
    if args.out:
        with args.out.open("xb") as f:
            f.write(content)
    else:
        require(content==(HERE/"limit/refresh.html").read_bytes(),"saved page")
        print("Matched the ANALYZE comparison.")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Does it pay to analyze ver?</title>
<style>
:root{color-scheme:light dark;--paper:#fcfdfc;--ink:#152d34;--muted:#486068;--line:#cbd9d9;--a:#345f95;--b:#a43f21;--c:#116960}
*{box-sizing:border-box}
@media(prefers-color-scheme:dark){:root{--paper:#101619;--ink:#e3edee;--muted:#b6c8cb;--line:#394c4e;--a:#94c5ff;--b:#ffb390;--c:#8ed5d4}}
body{margin:0 auto;padding:32px 22px 54px;max-width:850px;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;background:var(--paper);color:var(--ink)}
h1,h2{font-weight:620;letter-spacing:-.025em;line-height:1.2}
h1{font-size:clamp(28px,5vw,39px);margin:.4em 0}
h2{font-size:22px;margin:1.5em 0 .45em}
p{margin:.5em 0;max-width:74ch}
.note,small,footer,figcaption{color:var(--muted);font-size:14px}
code{font:.95em ui-monospace,monospace}
.controls{display:grid;grid-template-columns:1fr 1fr 1fr 1.15fr 1.5fr;gap:12px;margin:24px 0 14px}
label{color:var(--muted);font-size:14px;min-width:0}
select,input{font:inherit;font-size:16px;width:100%;height:40px;margin-top:4px;padding:6px;border:1px solid var(--line);border-radius:4px;color:var(--ink);background:var(--paper)}
:focus-visible{outline:2px solid var(--a);outline-offset:3px}
#result{border-top:1px solid var(--line);margin-top:20px;padding-top:12px}
#benefit{font-size:clamp(24px,4.4vw,36px);font-weight:600;letter-spacing:-.03em}
#benefit[data-sign="1"]{color:var(--c)}#benefit[data-sign="-1"],#warning{color:var(--b)}
#summary{margin-top:0}
figure{margin:18px 0}
.plot{display:grid;grid-template-columns:140px 1fr 95px;align-items:center;font-size:15px;column-gap:12px}
.plot b{font-weight:580;text-align:right}
.track{height:36px;position:relative;background:linear-gradient(to right,transparent calc(50% - .5px),var(--muted) calc(50% - .5px),var(--muted) calc(50% + .5px), transparent calc(50% + .5px))}
.track:before{content:"";position:absolute;top:50%;width:100%;height:1px;background:var(--line)}
.line,.dot,.mean{position:absolute;background:currentColor;top:50%;transform:translate(-50%,-50%)}
.line{height:3px;transform:translateY(-50%)}
.dot,.mean{width:7px;height:7px;border-radius:50%}
.dot{opacity:.63}.mean{width:10px;height:10px}
#before{color:var(--a)}#after{color:var(--c)}
.axis{grid-column:2;display:flex;justify-content:space-between;font-size:12px;color:var(--muted);text-align:center;position:relative}
.axis span{min-width:30%}.axis span:first-child{text-align:left}.axis span:last-child{text-align:right}
figcaption{margin-top:12px}
table{width:100%;font-size:15px;border-spacing:0;border-collapse:collapse;line-height:1.3}
th,td{text-align:right;font-weight:450;padding:8px 4px;border-bottom:1px solid var(--line)}
thead th,#total>*{font-weight:650}tr>:first-child{text-align:left;padding-left:0}tr>:last-child{padding-right:0}
footer{margin-top:26px;padding-top:12px;border-top:1px solid var(--line)}
@media(max-width:720px){
 body{padding:18px 15px 40px}.controls{grid-template-columns:1fr 1fr;gap:9px 14px}
 label:last-child{grid-column:span 2;display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:14px}
 .plot{grid-template-columns:100px 1fr 80px;gap:6px;font-size:14px}.track{height:40px}
}
@media(max-width:490px){
 body{font-size:15px}.plot{grid-template-columns:1fr auto;gap:0 12px}
 .track{grid-column:1/3;height:34px}.plot b{grid-column:2;grid-row:1}
 .axis{grid-column:1/3}.axis span{min-width:25%}table{font-size:13px}
 th,td{padding:7px 3px}td{min-width:66px}.plot+.plot{margin-top:9px}
}
</style>
<main>
<h1>Does it pay to analyze <code>ver</code>?</h1>
<p>I ran the same query after analyzing three columns or all four.
Both indexes were present. The rule could try the second index
and return to the original plan.</p>
<noscript>Turn on JavaScript to compare the saved measurements.</noscript>
<div class="controls">
<label>Updates on 7<select id="updates"><option>473</option><option>715</option></select></label>
<label>Matches<select id="entries"></select></label>
<label>Run<select id="idle"></select></label>
<label>Four readers<select id="mix">
<option value="packed">Packed</option><option value="even">Even</option>
<option value="only7">Only 7</option><option value="only8">Only 8</option></select></label>
<label>Calls per ANALYZE<input type="number" inputmode="numeric" min="1" max="1000000000" step="1" value="100000" id="calls" aria-describedby="warning"></label>
</div>
<p class="note" id="definition"></p>
<p role="alert" id="warning" hidden>Enter a whole number from 1 to 1,000,000,000.</p>
<section id="result">
<div aria-live="polite">
<output id="benefit"></output> <span>µs saved per completed call</span>
<p id="summary"></p>
</div>
<figure>
<div class="plot"><span>Live calls</span><div class="track" id="before"></div><b id="raw"></b></div>
<div class="plot"><span>With ANALYZE</span><div class="track" id="after"></div><b id="paid"></b></div>
<div class="plot"><div class="axis"><span id="lo"></span><span>0</span><span id="hi"></span></div></div>
<figcaption>Positive means I saved time by including <code>ver</code>.
Each dot is one schedule. The larger dot is the mean. The line gives the
95% interval from resampling the six schedules together for both column lists.</figcaption>
</figure>
<h2>What changed?</h2>
<table>
<thead><tr><th scope="col">µs per call unless noted</th><th scope="col">Without <code>ver</code></th><th scope="col">With <code>ver</code></th></tr></thead>
<tbody id="costs"></tbody>
</table>
<p class="note" id="compare"></p>
<p id="crossing"></p>
<h2>How I counted</h2>
<p>I timed 960 calls to the last reply and divided by 960.
The live times include choosing the index, discarded work and fallback.
The replay check measures the extra time over looking up a recorded answer
on a separate build. I don't charge it twice.</p>
<p>I spread one measured ANALYZE over the number of completed calls above.
The charge averages all four builds and includes the two local round trips.
Changing the call count only changes this charge. Each estimate uses the same warm calls.</p>
<p class="note">The original statement used the unique index on code. I timed it on the same connection.
The other index is on (tenant, ver). The opening rate is from the
diagnostic build across all four mixes. A different column list can
also change the original statement's time.</p>
<footer>PostgreSQL · B-tree index scans · Six schedules of four local readers ·
Offline calculations from prices.csv and plans.csv. No results are sent.</footer>
</section>
</main>
<script type="application/json" id="measurements">%%DATA%%</script>
<script>
"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("measurements").textContent);
const mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
const num=x=>Math.abs(x)<.0005?"0.000":x.toFixed(3).replace("-","−");
const signed=x=>(x>=.0005?"+":"")+num(x);
const text=(id,t)=>{$(id).textContent=t};
const description={
 packed:"One reader got all 240 calls on code 7. The others got 720 calls on code 8.",
 even:"Each reader got 60 calls on code 7 and 180 on code 8.",
 only7:"All four readers looked up code 7 on every call.",
 only8:"All four readers looked up code 8 on every call."
};
for(const key of Object.keys(data))$("idle").add(new Option({default:"Default",poll:"Poll",local:"Local"}[key],key));
function countOptions(){
 const u=$("updates").value;
 const n=Object.keys(data[$("idle").value][u]);
 const old=$("entries").value;
 $("entries").replaceChildren(...n.map(k=>new Option(k,k)));
 $("entries").value=n.includes(old)?old:n[1];
}
const weights=[];
function enumerate(prefix,left,weight){
 if(prefix.length===5){weights.push([[...prefix,left],weight]);return}
 let choose=1;
 for(let i=0;i<=left;i++){
   enumerate([...prefix,i],left-i,weight*choose);
   choose=choose*(left-i)/(i+1);
 }
}
enumerate([],6,1);
function bounds(a){
 const all=weights.map(([n,w])=>[a.reduce((total,x,i)=>total+n[i]*x,0)/6,w]).sort((a,b)=>a[0]-b[0]);
 function q(k){
   for(const [x,w] of all){
     if(k<w)return x;
     k-=w;
   }
   throw Error("missing observations");
 }
 return [q(1166),q(46656-1167)];
}
function plot(raw,paid){
 const limit=Math.max(.1,...raw.map(Math.abs),...paid.map(Math.abs))*1.12;
 const x=value=>50+50*value/limit;
 text("lo",signed(-limit));text("hi",signed(limit));
 function show(id,seq){
   const el=$(id),[a,b]=bounds(seq);
   el.replaceChildren();
   function draw(css,v,dy=0){
     const dot=document.createElement("span");
     dot.className=css; dot.style.left=x(v)+"%"; dot.style.marginTop=dy+"px";
     el.appendChild(dot);return dot;
   }
   draw("line",a).style.width=(x(b)-x(a))+"%";
   seq.forEach((v,i)=>{draw("dot",v,i%2?9:-9).title="Schedule "+(i+1)+"  "+signed(v)+" µs"});
   draw("mean",mean(seq));
   el.setAttribute("role","img");
   el.setAttribute("aria-label","95% interval "+signed(a)+" to "+signed(b)+". Six schedules "+seq.map(signed).join(", "));
 }
 show("before",raw);show("after",paid);
}
function display(){
 const n=Number($("calls").value);
 const ok=Number.isInteger(n)&&n>=1&&n<=1000000000;
 $("result").hidden=!ok;$("warning").hidden=ok;$("calls").setAttribute("aria-invalid",String(!ok));
 const mix=$("mix").value;
 text("definition",description[mix]);
 if(!ok)return;
 const pair=data[$("idle").value][$("updates").value][$("entries").value];
 const {without:a,with:b}=pair;
 const raw=a.map((r,i)=>r[mix].live-b[i][mix].live);
 const extra=b.map((r,i)=>r.fee-a[i].fee);
 const paid=raw.map((v,i)=>v-extra[i]/n);
 const gain=mean(paid),[lower,upper]=bounds(paid);
 text("benefit",signed(gain));$("benefit").dataset.sign=Math.abs(gain)<.0005?"0":String(Math.sign(gain));
 text("summary","95% interval "+signed(lower)+" to "+signed(upper)+" µs. Positive on "+
   paid.filter(x=>x>0).length+" of six schedules.");
 text("raw",signed(mean(raw)));text("paid",signed(gain));plot(raw,paid);
 const table=$("costs");table.replaceChildren();
 function line(id,label,value){
   const row=table.insertRow();row.id=id;
   const head=document.createElement("th");head.scope="row";head.textContent=label;row.appendChild(head);
   for(const set of [a,b])row.insertCell().textContent=value(set);
 }
 const avg=(set,k)=>mean(set.map(r=>r[mix][k]));
 const charge=set=>mean(set.map(r=>r.fee));
 const total=set=>avg(set,"live")+charge(set)/n;
 line("path","Index on 7",set=>[...new Set(set.flatMap(r=>r.paths))].map(k=>k==="U"?"code":"tenant, ver").join(" / "));
 line("opens","Opens on 7, all mixes",set=>(100*mean(set.map(r=>r.opened))/mean(set.map(r=>r.calls))).toFixed(3)+"%");
 line("stock","Unmodified PostgreSQL",set=>num(avg(set,"native")));
 line("live","Live choice",set=>num(avg(set,"live")));
 line("saving","Saved vs unmodified",set=>signed(avg(set,"against_stock")));
 line("within","Saved vs original",set=>signed(avg(set,"within")));
 line("choice","Extra over replay",set=>signed(avg(set,"cost")));
 line("analyze","ANALYZE, ms",set=>num(charge(set)/1000));
 line("charge","Charged per call",set=>num(charge(set)/n));
 line("total","Live plus ANALYZE",set=>num(total(set)));
 const cost=mean(extra),saving=mean(raw);
 let note;
 if(cost>0&&saving>0){
   const count=cost/saving;
   note="At these mean times, including ver pays for itself above about "+Math.max(1,Math.round(count)).toLocaleString("en-US")+" calls per ANALYZE.";
   if(count<1)note="At these mean times, including ver saves time even with one call per ANALYZE.";
 }else if(cost>=0&&saving<=0){
   note="At these mean times, spreading the charge over more calls cannot make including ver faster.";
 }else if(cost<0&&saving<0){
   note="In this sample the extra column cost less to analyze but the calls were slower. The two effects balance near "+(cost/saving).toLocaleString("en-US",{maximumFractionDigits:1})+" calls per ANALYZE.";
 }else{
   note="At these mean times, including ver costs no extra time for the refresh or the live calls.";
 }
 text("crossing",note+" This calculation uses the means only.");
 const vs=avg(b,"within")-avg(a,"within")-mean(extra)/n;
 text("compare","Adding ver changed the time for one ANALYZE by "+signed(mean(extra)/1000)+
      " ms. The change in saving against the original statement, after the charge, was "+signed(vs)+" µs per call.");
}
countOptions();
$("updates").addEventListener("change",()=>{countOptions();display()});
for(const id of ["idle","mix","entries"])$(id).addEventListener("change",display);
$("calls").addEventListener("input",display);
display();
</script>
</html>
"""


if __name__=="__main__":
    main()
