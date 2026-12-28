"""Build the offline Russian report from the replayed results.json structure."""
import argparse
from itertools import accumulate
import json
from pathlib import Path


def checked(data):
    # Fail on partial series and inconsistent totals instead of plotting missing values.
    ids = set()
    for r in data["series"]:
        key = (r["case"], r["rep"])
        if key in ids or any(len(r[name]) != 16 for name in ("bridge", "project", "predicted")):
            raise ValueError(f"Bad series {key}")
        ids.add(key)
        delta = list(accumulate(b-a for a,b in zip(r["project"], r["bridge"])))
        if delta != r["delta"] or (r["predicted"] == delta) != r["matches"]:
            raise ValueError(f"Inconsistent series {key}")
        for field, test in (("first_tie", lambda d: d == 0), ("first_win", lambda d: d < 0)):
            if r[field] != next((n for n,d in enumerate(delta,1) if test(d)), None):
                raise ValueError(f"Inconsistent crossing {key}")
    if not ids or any((case, k) not in ids for case,_ in ids for k in (0,1)):
        raise ValueError("Both rounds are required")
    comparisons = data["comparisons"]
    for name,g in comparisons.items():
        s = g["score"]
        points = [p for row in g["pairs"] for p in row["items"]]
        diff = [p["after"]-p["before"] for p in points]
        if not diff or [s[k] for k in ("win","tie","loss")] != [
                sum(d<0 for d in diff),diff.count(0),sum(d>0 for d in diff)]:
            raise ValueError(f"Inconsistent matrix {name}")
        for i,k in enumerate(("before","after")):
            total = sum(p[k] for p in points)
            prior = sum(row["prior"][i] for row in g["pairs"])
            if (total,prior,total+prior) != tuple(s[x][i] for x in ("probes","prior","including_prior")):
                raise ValueError(f"Inconsistent work {name}")
    horizon = [r for r in comparisons["horizon/seen"]["pairs"] if r["case"]=="t002844"]
    if {r["arm"] for r in horizon} != {"pinned-before","pinned-after"}:
        raise ValueError("Missing horizon controls")
    # Keep only the observations used by the report. Nothing is fetched at runtime.
    return dict(series=data["series"], horizon=horizon, workloads=data["workloads"],
                plans=data["plans"], scores={k:v["score"] for k,v in comparisons.items()})


HTML = r'''<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>B-tree · Стоимость повторного поиска</title>
<style>
:root{--ink:#172e37;--sub:#526875;--line:#dce4e4;--bed:#f2f5f4;--green:#006e60;--blue:#305cb8;--rust:#ac462c;--orange:#b46213;--paper:#fff;--mono:ui-monospace,Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bed);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
main,header{width:min(1160px,94%);margin:auto}header,.row,.between,.actions,.legend,nav,.control,.tag{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header,.between{justify-content:space-between}header{padding:18px 0;border-bottom:1px solid #d5dfdf;font-size:13px}.brand{display:flex;align-items:center;gap:10px;font-weight:720;letter-spacing:.03em}nav a{color:var(--sub);text-decoration:none;font-weight:550}nav a:hover{text-decoration:underline}
h1,h2,p{margin:0}h1{font-size:clamp(28px,3.8vw,44px);letter-spacing:-.043em;line-height:1.13;font-weight:725}h2{font-size:clamp(19px,2.2vw,25px);letter-spacing:-.026em;line-height:1.2}
.hero{padding:26px 0 21px}.hero p,.desc{color:var(--sub);margin-top:8px;max-width:84ch}.hero .sample{font:13px var(--mono);color:var(--green);padding:11px 0 0}
section{border:1px solid var(--line);border-radius:18px;background:var(--paper);padding:22px;margin-bottom:16px;box-shadow:0 2px 6px #183a461f;scroll-margin:10px}
.tag{color:var(--sub);font:600 12px var(--mono);text-transform:uppercase;letter-spacing:.075em;gap:7px;margin-bottom:6px}
button,select{cursor:pointer;border:1px solid #c7d4d7;border-radius:8px;padding:8px 11px;background:white;color:var(--ink);font:600 14px system-ui}select{font-family:var(--mono)}button:hover,select:hover{border-color:var(--green)}:focus-visible{outline:3px solid #53acbf;outline-offset:3px}
.switch{background:#edf1f1;padding:3px;border-radius:9px;display:inline-flex}.switch button{border:0;background:transparent;font-size:13px;color:var(--sub)}.switch button[aria-pressed=true]{background:var(--ink);color:#fff}
.control{gap:7px;font-size:13px;color:var(--sub)}.actions{gap:12px}
.stage{display:grid;grid-template-columns:minmax(0,1fr) 278px;gap:23px;margin-top:18px}
.panel{padding:17px;background:#f3f7f7;border-radius:13px;display:flex;flex-direction:column;justify-content:center;gap:11px}
#impact{font-size:32px;font-weight:700;letter-spacing:-.035em;line-height:1.1}.negative{color:var(--green)}.positive{color:var(--rust)}
.price{display:flex;justify-content:space-between;align-items:baseline;gap:8px;font-size:14px}.price b{font-size:17px}
.divider{height:1px;background:#d6e0e0}.small,small{font-size:13px;color:var(--sub)}.caption{margin-top:12px;font-size:13px;color:var(--sub)}.mono,code{font-family:var(--mono);font-size:.94em}
.legend{gap:16px;font-size:13px;min-height:27px;margin-top:12px}.legend span{display:inline-flex;align-items:center;gap:6px}
.key{display:inline-block;width:19px;border-top:3px solid currentColor}.key.dashed{border-top-style:dashed}.blue{color:var(--blue)}.green{color:var(--green)}.amber{color:var(--orange)}
#plot{width:100%;display:block;height:282px;touch-action:pan-y;cursor:crosshair}#plot text{fill:var(--sub);font:12px system-ui}#plot text.selected{fill:white;font-weight:700}
.seek{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:14px}.seek label{font-weight:600}.seek input{width:100%;margin:0;accent-color:var(--green);cursor:pointer;height:32px}.seek output{font:600 16px var(--mono)}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:18px}.arm{border:1px solid var(--line);border-radius:13px;padding:14px;min-width:0}.arm h3{margin:0 0 6px;font-size:16px}.arm table{margin-top:12px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:right;border-bottom:1px solid #e4e9e9;padding:9px 7px;white-space:nowrap}th{font-size:12px;font-weight:600;color:var(--sub);background:#f4f7f7}td:first-child,th:first-child{text-align:left}tbody tr:last-child td{border:0}tbody tr:hover{background:#f6faf9}
td b{font-weight:675}td em{font:12px var(--mono);color:var(--sub);margin-left:4px}tr.total td{font-weight:700;border-top:1px solid #c6d6d5}
.matrix{overflow-x:auto;margin-top:15px}.bar{height:9px;border-radius:3px;overflow:hidden;display:flex;min-width:70px}.bar i:nth-child(1){background:#108373}.bar i:nth-child(2){background:#c9d5d9}.bar i:nth-child(3){background:#ca654a}
.mini{display:none}.dot{width:9px;height:9px;display:inline-block;border-radius:50%}footer{margin:20px auto 30px;color:var(--sub);font-size:13px;max-width:90ch;text-align:center}
@media(max-width:850px){.stage{grid-template-columns:1fr;gap:13px}.panel{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 24px}.panel .divider{display:none}.panel .small{grid-column:1/-1}.grid2{grid-template-columns:1fr}.actions{gap:8px}#plot{height:245px}section{padding:16px}}
@media(max-width:560px){body{font-size:14px}header{gap:12px;padding:14px 0}nav{width:100%;justify-content:space-between}section{padding:13px;border-radius:14px}.panel{display:flex;gap:8px;padding:13px}.grid2{gap:10px}.arm{padding:11px}.hero{padding:18px 0}.legend{gap:8px 11px;font-size:12px}.hero .sample{line-height:1.65}button,select{padding:8px}.seek{gap:8px}.control{gap:4px}.switch button{font-size:12px}th,td{padding:7px 5px}#matrix td:nth-child(3),#matrix th:nth-child(3),#matrix td:nth-child(7),#matrix th:nth-child(7){display:none}#matrix td,#matrix th{font-size:12px;padding:8px 4px}#matrix td:first-child{white-space:normal;overflow-wrap:anywhere;max-width:122px}#matrix th:first-child{white-space:normal}#matrix td:first-child code{display:block}.mini{display:block;color:var(--sub);font-size:11px}.arm table{font-size:13px}}
@media print{body{background:white}section{box-shadow:none;break-inside:avoid}nav,.seek{display:none}}
</style></head>
<body>
<header><div class="brand"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><rect width="26" height="26" rx="7" fill="#006e60"/><path d="M13 6v6M6 17v-5h14v5" stroke="white" fill="none" stroke-width="1.7"/><g fill="#fff"><circle cx="13" cy="6" r="2.4"/><circle cx="6" cy="18" r="2.4"/><circle cx="13" cy="18" r="2.4"/><circle cx="20" cy="18" r="2.4"/></g><path d="M13 12v5" stroke="white" stroke-width="1.7"/></svg> B-tree / PostgreSQL</div>
<nav><a href="#series">Повторы</a><a href="#horizon">Горизонт</a><a href="#matrix">Матрица</a></nav></header>
<main><div class="hero"><h1>Стоимость повторного поиска</h1>
<p>Считаем обращения к буферам у корня плана, включая повторные попадания и чтения. Меньше B означает меньше обращений. Время выполнения здесь не измеряется.</p>
<div class="sample" id="sample"></div></div>
<section id="series">
<div class="between"><div><div class="tag">01 · Ключ 7</div><h2>Первые 16 вызовов</h2></div>
<div class="actions"><label class="control">Сценарий <select id="case"></select></label><label class="control">Раунд <select id="rep"></select></label></div></div>
<p class="caption" id="sampleSeries"></p><div class="stage"><div style="min-width:0">
<div class="between"><div class="switch" id="mode"><button type="button" aria-pressed="true" data-mode="sum">Суммы B</button><button type="button" aria-pressed="false" data-mode="diff">Разность и прогноз</button></div><span class="small" id="match"></span></div>
<div class="legend" id="legend"></div>
<svg id="plot" role="img" aria-label="Накопленные обращения за первые N вызовов"></svg>
<div class="seek"><label for="n">Вызовов</label><input id="n" type="range" min="1" max="16" value="16"><output for="n" id="label">16 / 16</output></div>
</div>
<div class="panel" id="panel" aria-live="polite"></div></div>
<p class="caption" id="anchor"></p>
<p class="caption">В каждом раунде один подготовленный запрос, без отдельного начального прогрева. Первый вызов входит в сумму. Условие проверки прогноза — совпадение всех 16 накопленных разностей в каждом из двух раундов.</p>
</section>
<section id="horizon">
<div class="tag">02 · t002844</div><h2>Когда сняли удержание горизонта</h2>
<p class="desc">Сравниваем два порядка действий. В обоих случаях основной запрос планируется после освобождения старой транзакции. Различается её состояние во время предварительного чтения.</p>
<div class="grid2" id="arms"></div>
<p class="caption">В ячейках слева project, справа seen. U — индекс acct_u, V — acct_ver, S — последовательное чтение. Буква B перед путём обозначает bitmap. Итог каждого раунда включает предварительное чтение один раз и оба основных поиска.</p>
</section>
<section id="matrix">
<div class="between"><div><div class="tag">03 · Оба ключа</div><h2>Сравнение с project</h2></div>
<label class="control">Сумма B <select id="account"><option value="including_prior">С предварительным чтением</option><option value="probes">Только основные запросы</option></select></label></div>
<div class="legend"><span><i class="dot" style="background:#108373"></i>Выигрыш</span><span><i class="dot" style="background:#c9d5d9"></i>Равенство</span><span><i class="dot" style="background:#ca654a"></i>Проигрыш</span></div>
<div class="matrix"><table><thead><tr><th>Этап / кандидат</th><th>Пар</th><th>Доли</th><th>В</th><th>Р</th><th>П</th><th>project → кандидат</th><th>Δ B</th></tr></thead><tbody id="body"></tbody></table></div>
<p class="caption" id="note"></p>
</section><footer>Источник — парные результаты Workbench из results.json. Значение B включает Shared и Local, Hit и Read. Блоки дочерних узлов повторно не прибавляются.</footer></main>
<script type="application/json" id="data">__DATA__</script>
<script>
'use strict';
const $=id=>document.getElementById(id);
const db=JSON.parse($('data').textContent);
const f=n=>n.toLocaleString('ru-RU'), signed=x=>x>0?'+'+f(x):x<0?'−'+f(-x):'0';
const color=x=>x<0?'negative':x>0?'positive':'';
const safe=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const cum=a=>{let sum=0;return a.map(x=>sum+=x)};
const options=(id,a,k)=>{$(id).replaceChildren(...a.map(v=>new Option(k(v),String(v))))};
const cases=[...new Set(db.series.map(r=>r.case))].sort();
options('case',cases,c=>c);
if(cases.includes('t002844'))$('case').value='t002844';
const current=()=>db.series.filter(r=>r.case===$('case').value);
let mode='sum', chartArea;
$('sample').textContent='Весь опыт · '+f(db.workloads)+' запусков на свежих кластерах · '+f(db.plans)+' планов';
$('sampleSeries').textContent=cases.length+' сценария · '+db.series.length+' серий по 16 вызовов на сборку · released-analyze';
function series(){
  const rep=$('rep').value;
  options('rep',current().map(r=>r.rep).sort((a,b)=>a-b),k=>String(k+1));
  if(rep && current().some(r=>String(r.rep)===rep)) $('rep').value=rep;
  draw();
}
function graph(lines,n){
  const svg=$('plot'), w=Math.max(235,svg.clientWidth), h=svg.clientHeight||260;
  const values=lines.flatMap(l=>l.a);
  const low=Math.min(0,...values),high=Math.max(0,...values);
  const raw=Math.max(1,(high-low)/5), base=10**Math.floor(Math.log10(raw));
  const tick=[1,2,2.5,5,10].map(k=>base*k).find(k=>k>=raw) || 10*base;
  const a=Math.floor(low/tick)*tick,b=Math.ceil(high/tick)*tick|| (a===0?tick:0);
  const left=10+Math.max(f(a).length,f(b).length)*7.5,top=18,right=w-17,bottom=h-32;
  const X=j=>left+(right-left)*j/15,Y=value=>bottom-(value-a)/(b-a)*(bottom-top);
  chartArea={left,right};
  let s='';
  for(let i=0;i<=Math.round((b-a)/tick);i++){
    const v=a+i*tick,y=Y(v);
    s+='<line x1="'+left+'" y1="'+y+'" x2="'+right+'" y2="'+y+'" stroke="'+(v===0?'#99acb1':'#e0e7e8')+'"/><text x="'+(left-7)+'" y="'+(y+4)+'" text-anchor="end">'+f(v)+'</text>';
  }
  const xc=X(n-1);
  s+='<line x1="'+xc+'" x2="'+xc+'" y1="'+(top-7)+'" y2="'+bottom+'" stroke="#8ba3ab" stroke-dasharray="3 3"/>';
  for(let j=0;j<16;j++){
    const sel=j+1===n;
    if(!sel&&w<440&&j!==0&&j!==15&&((j+1)%3||Math.abs(j+1-n)<2))continue;
    if(!sel&&w<350&&Math.abs(j+1-n)<2)continue;
    if(sel)s+='<rect x="'+(X(j)-12)+'" y="'+(bottom+5)+'" width="24" height="22" rx="6" fill="#172e37"/>';
    s+='<text x="'+X(j)+'" y="'+(bottom+20)+'" text-anchor="middle" class="'+(sel?'selected':'')+'">'+(j+1)+'</text>';
  }
  for(const l of lines){
    const points=l.a.map((v,j)=>X(j)+','+Y(v)).join(' ');
    s+='<polyline points="'+points+'" stroke="'+l.c+'" stroke-linejoin="round" fill="none" stroke-width="'+(l.dash?2.3:3)+'" '+(l.dash?'stroke-dasharray="5 6"':'')+'/>';
    if(!l.dash)l.a.forEach((v,j)=>s+='<circle cx="'+X(j)+'" cy="'+Y(v)+'" r="2.6" fill="'+l.c+'"/>');
  }
  for(const l of lines){
    s+='<circle cx="'+xc+'" cy="'+Y(l.a[n-1])+'" r="'+(l.dash?7:4.7)+'" fill="'+(l.dash?'none':l.c)+'" stroke="'+(l.dash?l.c:'#fff')+'" stroke-width="2"/>';
  }
  svg.setAttribute('viewBox','0 0 '+w+' '+h);
  svg.innerHTML=s;
  svg.setAttribute('aria-label',lines.map(l=>l.label+' за '+n+' вызовов '+f(l.a[n-1])).join('. '));
  $('legend').innerHTML=lines.map(l=>'<span><i class="key '+(l.dash?'dashed':'')+'" style="color:'+l.c+'"></i>'+l.label+'</span>').join('');
}
function draw(){
  const group=current(),r=group.find(x=>String(x.rep)===$('rep').value);
  if(!r)return;
  const n=Number($('n').value),i=n-1,p=cum(r.project),b=cum(r.bridge);
  const d=r.delta[i],pred=r.predicted[i];
  const ok=group.filter(x=>x.matches).length;
  $('match').textContent='Все 16 точек совпали в '+ok+' из '+group.length+' раундов';
  $('label').textContent=n+' / 16';
  const lines=mode==='sum'?[
    {label:'project',a:p,c:'#305cb8'},{label:'bridge',a:b,c:'#00786a'},
    {label:'bridge по прогнозу Δ',a:p.map((v,j)=>v+r.predicted[j]),c:'#b46213',dash:true}
  ]:[{label:'Фактическая Δ B',a:r.delta,c:'#00786a'},{label:'Прогноз Δ B',a:r.predicted,c:'#b46213',dash:true}];
  graph(lines,n);
  $('anchor').textContent=mode==='sum'?'Пунктир — измеренная сумма project плюс прогноз разности. Это условная линия сравнения, самостоятельного прогноза суммы bridge нет.':'Δ B = сумма bridge − сумма project. Отрицательная разность означает экономию. Если линии совпадают, пунктир проходит поверх фактической линии.';
  const item=(t,x,c='')=>'<div class="price"><span>'+t+'</span><b class="'+c+'">'+x+'</b></div>';
  $('panel').innerHTML='<div><div class="tag">Δ за N = '+n+'</div><div id="impact" class="'+color(d)+'">'+signed(d)+' B</div><div class="small">'+(d<0?'Меньше у bridge':d>0?'Меньше у project':'Суммы равны')+'</div></div>'+
    '<div class="divider"></div>'+item('Σ project',f(p[i]),'blue')+item('Σ bridge',f(b[i]),'green')+item('Прогноз Δ',signed(pred),'amber')+item('Факт − прогноз',signed(d-pred))+
    '<div class="divider"></div>'+item('Первое равенство',r.first_tie||'—')+item('Первый выигрыш bridge',r.first_win||'—')+
    '<div class="small">Номера вызовов по всей серии. Прочерк — события за 16 вызовов не было.</div>';
}
$('case').onchange=series;$('rep').onchange=draw;$('n').oninput=draw;
for(const btn of $('mode').querySelectorAll('button')){
  btn.onclick=()=>{mode=btn.dataset.mode;for(const b of $('mode').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b===btn));draw()};
}
function pick(e){
  const {left,right}=chartArea,px=e.clientX-$('plot').getBoundingClientRect().left;
  const n=Math.max(1,Math.min(16,Math.round((px-left)/(right-left)*15)+1));
  if(n!==Number($('n').value)){$('n').value=n;draw()}
}
$('plot').onpointerdown=pick;
$('plot').onpointermove=e=>{if(e.buttons===1)pick(e)};
window.addEventListener('resize',draw);
function showHorizon(){
  $('arms').innerHTML=['pinned-before','pinned-after'].map((arm,k)=>{
    const rows=db.horizon.filter(r=>r.arm===arm).sort((a,b)=>a.rep-b.rep);
    function cells(label,L,R,paths=[],isTotal=false){
      return '<tr class="'+(isTotal?'total':'')+'"><td>'+label+'</td><td>'+f(L)+'<em>'+safe(paths[0]||'')+'</em></td><td>'+f(R)+'<em>'+safe(paths[1]||'')+'</em></td><td class="'+color(R-L)+'">'+signed(R-L)+'</td></tr>';
    }
    const body=rows.map(r=>{
      const hot=r.items.find(i=>i.key==='hot'),cold=r.items.find(i=>i.key==='cold');
      return '<tbody><tr><th>Раунд '+(r.rep+1)+'</th><th>project</th><th>seen</th><th>Δ B</th></tr>'+
        cells('Проба',...r.prior)+cells('Ключ 7',hot.before,hot.after,hot.paths)+cells('Ключ 8',cold.before,cold.after,cold.paths)+
        cells('Сумма B',r.prior[0]+hot.before+cold.before,r.prior[1]+hot.after+cold.after,[],true)+'</tbody>';
    }).join('');
    return '<div class="arm"><h3>'+(k?'Сняли после пробы':'Сняли до пробы')+'</h3><div class="small">'+(k?'Проба → освобождение → запросы':'Освобождение → проба → запросы')+'</div><table>'+body+'</table></div>';
  }).join('');
}
function matrix(){
  const order=['bridge/bridge','initial/bridge','prior7/seen','prior8/seen','newfirst/bridge','newfirst/seen','newsteady/bridge','newprior7/seen','newprior8/seen','horizon/seen','cross/seen'];
  const field=$('account').value;
  const labels={bridge:'Матрица',initial:'Первый вызов',prior7:'Проба по 7',prior8:'Проба по 8',newfirst:'Новые · первый',newsteady:'Новые · повтор',newprior7:'Новые · проба 7',newprior8:'Новые · проба 8',horizon:'Горизонт',cross:'INCLUDE и режим плана'};
  $('body').innerHTML=Object.entries(db.scores).sort(([a],[b])=>order.indexOf(a)-order.indexOf(b)).map(([id,s])=>{
    const [stage,bld]=id.split('/'),total=s.win+s.tie+s.loss,[a,b]=s[field];
    const parts=[s.win,s.tie,s.loss].map(n=>'<i style="width:'+(100*n/total)+'%"></i>').join('');
    const title=f(a)+' → '+f(b);
    return '<tr title="'+safe(id)+'"><td>'+safe(labels[stage]||stage)+' <code>'+safe(bld)+'</code><span class="mini">'+title+'</span></td><td>'+f(total)+'</td><td><div class="bar" aria-hidden="true">'+parts+'</div></td><td class="negative">'+s.win+'</td><td>'+s.tie+'</td><td class="positive">'+s.loss+'</td><td>'+title+'</td><td class="'+color(b-a)+'">'+signed(b-a)+'</td></tr>';
  }).join('');
  $('note').textContent='Пара — один ключ в одном раунде на двух сборках. Ключ 7 выполняется первым, ключ 8 вторым. В, Р, П считаются только по основным автоматическим планам. '+(field==='probes'?'Суммы учитывают два ключа без пробы.':'К сумме по двум ключам добавлена каждая записанная проба один раз.')+' Прогревы без записи и принудительные пути исключены. Сравнивайте сборки внутри строки.';
}
$('account').onchange=matrix;
series();showHorizon();matrix();
</script></body></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results",type=Path)
    parser.add_argument("html",type=Path)
    args = parser.parse_args()
    payload = checked(json.loads(args.results.read_bytes()))
    # Escape markup before embedding JSON inside a raw-text script element.
    encoded = json.dumps(payload,ensure_ascii=True,separators=(",",":"),allow_nan=False).replace("<",r"\u003c")
    with args.html.open("x",encoding="utf-8",newline="\n") as f:
        f.write(HTML.replace("__DATA__",encoded))


if __name__ == "__main__":
    main()
