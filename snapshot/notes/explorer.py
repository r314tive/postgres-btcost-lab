"""Produce a local no-dependency explorer. No data are read by the browser."""
import json,sys,os
from pathlib import Path
from statistics import median
from itertools import accumulate
if __package__:
    from . import holdout_review as h,refresh_stream as s
else:import holdout_review as h,refresh_stream as s
ROOT=h.ROOT
def data(tests):
    pairs=h.usable(tests)
    versions=['btmiss','project','base','v2','tail','center','hedge','locality']
    assert set(versions)==set(tests[0]['order'])
    meta={r['id']:[r['block'],r['params'],r['novel']]for r in tests}
    rows=[[r['id'],k,[[z[v][f]for f in ('path','b','best','cost','planning','ms','forced')]for v in versions]]for r,k,z in pairs]
    series={}
    for tag,x,f,z,clocks in s.cases():
        q=x['params']
        key=str(q['pair'])+q['order'][0]+str(q['analyze'])
        series.setdefault(key,[]).append(list(accumulate(z,initial=f))[1:])
    assert len(series)==12 and all(len(series[k])==3 for k in series)
    streams={k:[round(median(r)/1000,3)for r in zip(*seq,strict=True)]for k,seq in series.items()}
    assert streams['4btmiss1'][-1]==578.934
    return dict(rows=rows,meta=meta,vers=versions,streams=streams,stamp=tests[-1]['created'])
HTML=r'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'">
<title>PostgreSQL · Выбор пути в B-tree</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#142f38;background:#f4f4ee;font:16px/1.53 system-ui,Arial,sans-serif;font-variant-numeric:tabular-nums}main{max-width:1180px;padding:38px 26px 52px;margin:auto}h1{font-size:clamp(32px,5vw,57px);font-weight:620;letter-spacing:-.05em;line-height:1.04;margin:12px 0 16px}h2{font-size:26px;letter-spacing:-.025em;margin:7px 0 11px}p{margin:6px 0 14px;max-width:910px}.over{letter-spacing:.11em;font:600 12px/1.5 monospace;text-transform:uppercase;color:#136968}aside,small,.hint{color:#4b6067;font-size:14px}section{margin-top:30px;border-top:1px solid #aebdbc;padding-top:22px}
.filter,.bar{display:flex;gap:14px;flex-wrap:wrap;align-items:end}.filter{margin:16px 0}.bar{justify-content:space-between;align-items:center;margin-top:12px}label{font-size:13px;font-weight:600;display:grid;gap:4px}select,button,input{font:inherit;color:inherit}button,select{cursor:pointer;border:1px solid #adc1bd;border-radius:6px;background:#fff;padding:8px 11px}select{font-size:15px;font-weight:500}button:hover,button:focus,select:focus{border-color:#146b69!important}button:disabled{opacity:.42;cursor:default}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:12px}.metrics div,article,.scroll{background:#fff;border:1px solid #dce1dc;border-radius:10px}.metrics div{padding:14px 18px;font-size:13px}.metrics b{display:block;font-size:clamp(23px,2.4vw,36px);letter-spacing:-.04em;font-weight:630}.dist{display:flex;height:12px;border-radius:4px;overflow:hidden;background:#d3d9d4}.good{color:#096156}.bad{color:#ae3e24}.scroll{overflow:auto}table{border-collapse:collapse;min-width:810px;width:100%;text-align:right;font-size:14px}th,td{padding:9px 13px;border-bottom:1px solid #edf0ed;white-space:nowrap}th{font-size:12px;background:#e6eeea}th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}td button{font:14px monospace;color:#09635e;padding:3px 6px;border-color:#c7e2db}tr:last-child td{border-bottom:0}tr.pick{background:#e8f4ec}
article{padding:20px;margin-top:16px}code{overflow-wrap:anywhere;white-space:pre-wrap;color:#28434b}#detail{font-size:14px;overflow-wrap:anywhere}#detail p{margin:5px 0}#detail b{font-size:16px}input[type=range]{width:100%;accent-color:#125d59;margin:6px 0}#chart{width:100%;height:auto;max-height:300px}#chart text{fill:#4b6067;font:14px system-ui}#tally{font-weight:600;font-size:18px}#outcome{font-size:15px}.muted{color:#657b80}.rule{margin-top:20px}
@media(max-width:750px){main{padding:24px 12px}.metrics{grid-template-columns:1fr 1fr}.metrics div{padding:9px 11px}article{padding:12px}.filter{gap:9px}#chart text{font-size:20px}}
</style></head>
<body><main>
<div class="over">PostgreSQL 20devel · 9a96fa1fb5bb · 28 декабря 2026</div>
<h1>Сколько стоит выбор индекса</h1>
<p>Сравните восемь зафиксированных сборок на одних и тех же данных. Меньшее число обращений B означает меньшую работу с буферами. По времени вызова победитель может быть другим.</p>
<aside id="stamp">Данные встроены в файл. Для работы фильтров откройте его локально в браузере с JavaScript.</aside>
<section>
<div class="over">01 · Отложенная серия</div><h2>Выбор плана для каждого запроса</h2>
<p class="hint">base — исходный PostgreSQL. project — предыдущая реализация. btmiss добавляет к ней поправку на рост группы. По умолчанию первыми показаны самые крупные потери относительно контроля.</p>
<div class="filter">
<label>Сборка<select id="test"></select></label><label>Контроль<select id="ref"></select></label>
<label>Форма<select id="kind"><option value="">Все</option><option>full</option><option>any1</option><option>prefix</option><option>hot</option><option>cold</option></select></label>
<label>Блок, КиБ<select id="size"><option value="">Все</option><option>8</option><option>32</option></select></label>
<label>План<select id="mode"><option value="">Все</option><option>generic</option><option>custom</option></select></label>
<label>Порядок<select id="sort"><option value="loss">Проигрыш</option><option value="win">Выигрыш</option><option value="risk">Риск R</option><option value="mass">Обращения</option></select></label>
</div>
<div class="metrics" id="metrics"></div><div class="dist" id="dist"></div><p id="legend" class="hint"></p>
<div class="scroll"><table><thead><tr><th>Загрузка</th><th>Запрос</th><th>КиБ</th><th>Режим</th><th>Выбранный путь</th><th>B</th><th>B контроля</th><th>К контролю</th><th>R</th></tr></thead><tbody id="results"></tbody></table></div>
<div class="bar"><button id="prev">← Назад</button><small id="range"></small><button id="next">Дальше →</button></div>
<article id="detail"></article>
<aside class="rule">Нажмите номер загрузки для просмотра параметров и цен. B — сумма попаданий и чтений у корня EXPLAIN. R делит это число на минимум среди измеренных путей той же сборки. R = 1 не гарантирует глобальный оптимум. Время в карточке — одиночный замер EXPLAIN, без клиента. Веса запросов здесь одинаковы. В отчёте G выравнивает веса загрузок.</aside>
<p class="hint">full и any1 ищут по трём текстовым столбцам, prefix — по префиксу и id. У hot есть история обновлений либо он назначен для них в контроле, cold — соседний ключ. Это деление не означает горячий и холодный кеш.</p>
</section>
<section>
<div class="over">02 · Отдельный опыт на 8 КиБ</div><h2>Когда окупится ANALYZE</h2>
<p>В каждом соединении прогрели два подготовленных запроса. В одной серии сразу продолжили чтение, в другой сначала обновили статистику. Передвиньте ползунок, чтобы сравнить стоимость работы за выбранное число кругов.</p>
<article>
<div class="filter"><label>Набор данных<select id="case"><option value="4">P4 · 121 арендатор</option><option value="3">P3 · 23 арендатора</option><option value="0">P0 · 2 арендатора</option></select></label><label>Версия<select id="build"><option>btmiss</option><option>base</option></select></label></div>
<div id="tally"></div>
<svg id="chart" viewBox="0 0 880 260" role="img" aria-label="Сумма времени вызовов libpq по кругам в миллисекундах"></svg>
<label>Число кругов<input type="range" min="1" max="160" value="160" id="round"></label>
<div class="bar"><b class="bad" id="keep"></b><b class="good" id="renew"></b></div><p id="outcome"></p></article>
<aside class="rule">Медианы трёх накопленных сумм вызовов libpq по каждому варианту. В зелёной линии учтено однократное время ANALYZE. Круг содержит 14 запросов, по семь ключей для двух форм условия. Измерения на одном стенде в памяти. Это иллюстрация на конкретных нагрузках, без оценки будущей частоты обновлений.</aside>
</section></main>
<script type="application/json" id="payload">@@DATA@@</script>
<script>
'use strict';
const by=id=>document.getElementById(id), data=JSON.parse(by('payload').textContent);
const num=(x,d=0)=>x.toLocaleString('ru-RU',{maximumFractionDigits:d,minimumFractionDigits:d});
const ratio=x=>num(x,x<0.01?6:3);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const steps=12;
let offset=0,all=[],pick=0;
function filtered(a,b,kind,size,mode,sort){
 const rows=[];
 for(const [id,q,arr] of data.rows){
  const [block,p]=data.meta[id];
  if((kind&&q!==kind)||(size&&block!==+size)||(mode&&mode!==p.mode))continue;
  const x=arr[a],y=arr[b],l=x[1]/y[1],r=x[1]/x[2];
  rows.push({id,q,block,p,x,y,l,r,rank:{win:l,loss:-l,risk:-r,mass:-x[1]}[sort]});
 }
 return rows.sort((a,b)=>a.rank-b.rank);
}
function details(i){
 const d=all[i];pick=i;
 if(!d){by('detail').textContent='Нет наблюдений для выбранных условий.';return;}
 function info(v,z){
  const f=Object.entries(z[6]).map(([a,b])=>esc(a)+' '+b).join(' · ');
  return '<p><b>'+esc(v)+'</b>  ·  '+esc(z[0])+'  ·  '+num(z[1])+' B  ·  минимум '+num(z[2])+'  ·  цена '+num(z[3],2)+'  ·  планирование '+num(z[4],3)+' мс  ·  исполнение '+num(z[5],3)+' мс</p><p class="hint">Принудительные пути &nbsp; '+f+'</p>';
 }
 by('detail').innerHTML='<div class="over">'+esc(d.id)+' · '+esc(d.q)+'</div>'+info(by('test').value,d.x)+info(by('ref').value,d.y)+'<code>'+esc(JSON.stringify(d.p))+'</code><p class="hint">Исходные планы в архиве &nbsp; records/'+esc(d.id)+'.json.gz</p>';
}
function page(){
 const end=Math.min(all.length,offset+steps);
 if(pick<offset||pick>=end)pick=offset;
 by('results').innerHTML=all.slice(offset,end).map((d,j)=>'<tr class="'+(offset+j===pick?'pick':'')+'"><td><button data-index="'+(offset+j)+'">'+d.id+'</button></td><td>'+d.q+'</td><td>'+d.block+'</td><td>'+d.p.mode+'</td><td>'+esc(d.x[0])+'</td><td>'+num(d.x[1])+'</td><td>'+num(d.y[1])+'</td><td class="'+(d.l>1?'bad':d.l<1?'good':'muted')+'">'+ratio(d.l)+'</td><td>'+ratio(d.r)+'</td></tr>').join('');
 by('range').textContent=(all.length?offset+1:0)+'–'+end+' из '+all.length;
 by('prev').disabled=offset===0;by('next').disabled=end===all.length;details(pick);
}
function update(){
 offset=pick=0;all=filtered(data.vers.indexOf(by('test').value),data.vers.indexOf(by('ref').value),by('kind').value,by('size').value,by('mode').value,by('sort').value);
 const n=all.length,win=all.filter(r=>r.l<1).length,loss=all.filter(r=>r.l>1).length,tie=n-win-loss;
 const B=all.reduce((a,r)=>a+r.x[1],0),C=all.reduce((a,r)=>a+r.y[1],0);
 by('metrics').innerHTML=[['Запросов',num(n)],['Σ B сборки',num(B)],['Σ B контроля',num(C)],['Худшее R',n?ratio(Math.max(...all.map(x=>x.r))):'—']].map(([k,v])=>'<div>'+k+'<b>'+v+'</b></div>').join('');
 by('dist').innerHTML=n?[win,tie,loss].map((x,i)=>'<div style="width:'+100*x/n+'%;background:'+['#148375','#c7d0cd','#c55135'][i]+'"></div>').join(''):'';
 by('legend').innerHTML='<b class="good">Выигрыш '+win+'</b> &nbsp;·&nbsp; Равенство '+tie+' &nbsp;·&nbsp; <b class="bad">Потеря '+loss+'</b>';
 page();
}
function draw(){
 const n=+by('round').value,p=by('case').value+by('build').value;
 const a=data.streams[p+'0'],b=data.streams[p+'1'],max=Math.ceil(Math.max(a[159],b[159])/100)*100;
 const X=i=>61+795*i/159,Y=v=>220-192*v/max;
 let text='';
 for(let i=0;i<5;i++){
  const v=max*i/4,y=Y(v);
  text+='<path d="M61 '+y+'H856" stroke="#d7e1df"/><text x="52" y="'+(y+5)+'" text-anchor="end">'+num(v)+'</text>';
 }
 for(let i of [1,40,80,120,160])text+='<text x="'+X(i-1)+'" y="249" text-anchor="middle">'+i+'</text>';
 for(let [s,col] of [[a,'#b74529'],[b,'#087a69']]){
  text+='<polyline fill="none" stroke="'+col+'" stroke-width="3" points="'+s.map((v,i)=>X(i)+','+Y(v)).join(' ')+'"/><circle fill="'+col+'" cx="'+X(n-1)+'" cy="'+Y(s[n-1])+'" r="5"/>';
 }
 by('chart').innerHTML=text+'<path d="M'+X(n-1)+' 18V220" stroke="#233f46" stroke-dasharray="4 4"/>';
 by('tally').textContent='Круг '+n+' из 160  ·  Запросов '+num(14*n);
 by('keep').textContent='Без ANALYZE  '+num(a[n-1],2)+' мс';by('renew').textContent='С ANALYZE  '+num(b[n-1],2)+' мс';
 const delta=a[n-1]-b[n-1];
 by('outcome').textContent='На этом отрезке обновление статистики '+(delta>0?'сэкономило ':'добавило ')+num(Math.abs(delta),2)+' мс.';
}
by('stamp').textContent='Загрузок '+Object.keys(data.meta).length+' · Допустимых запросов '+data.rows.length+' · Последняя запись '+data.stamp.replace('T',' ');
for(const key of ['test','ref'])by(key).innerHTML=data.vers.map(v=>'<option>'+v+'</option>').join('');
by('test').value='btmiss';by('ref').value='base';
for(const id of ['test','ref','kind','mode','size','sort'])by(id).onchange=update;
by('results').onclick=ev=>{const i=ev.target.dataset.index;if(i!==undefined){pick=+i;page();}};
by('prev').onclick=()=>{offset=Math.max(0,offset-steps);page();};
by('next').onclick=()=>{if(offset+steps<all.length)offset+=steps;page();};
by('round').oninput=by('case').onchange=by('build').onchange=draw;
update();draw();
</script></body></html>
'''
def build(tests):
    encoded=json.dumps(data(tests),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    return HTML.replace('@@DATA@@',encoded).encode()
def save(tests):
    body=build(tests)
    for dest in [ROOT/'notes/explorer.html',ROOT.parents[1]/'outputs/btcost-explorer.html' if ROOT.parent.name=='work'else ROOT/'btcost-explorer.html']:
        tmp=dest.with_name('.'+dest.name+'.'+str(os.getpid()))
        tmp.write_bytes(body);tmp.replace(dest)
if __name__=='__main__':
    tests=h.load()
    if '--write'in sys.argv:save(tests)
    elif '--verify'in sys.argv:assert (ROOT/'notes/explorer.html').read_bytes()==build(tests)
    print('Explorer',len(tests),'tables and',len(h.usable(tests)),'queries')
