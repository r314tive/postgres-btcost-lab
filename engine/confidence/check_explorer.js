// Optional Node.js test of the offline report using in-memory controls.
// Run only on this trusted local explorer. No network or browser session.
'use strict';
const fs=require('fs'),vm=require('vm');
const html=fs.readFileSync('explorer.html','utf8');
if (/<script\s+src=|https?:\/\/|\bfetch\(|\bXMLHttpRequest\b/.test(html)) throw Error('Expected a self-contained HTML');
let dom={}; for(const id of html.matchAll(/id="([a-z]+)"/g))dom[id[1]]={addEventListener(e,cb){this.cb=cb},replaceChildren(...args){this.opts=args;this.value=args[0].value}};
dom.volume.value='100';dom.millions.value='100';dom.mix.value='100';dom.mode.value='us';
let c={document:{getElementById(id){if(!dom[id])throw Error(id);return dom[id]}},Option:function(label,value){this.value=value;this.label=label}};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],c);
let passes=0;
function csv(filename){
 const [head,...lines]=fs.readFileSync('tables/'+filename,'utf8').trim().split(/\r?\n/);
 const fields=head.split(',');
 return lines.map(line=>Object.fromEntries(line.split(',').map((v,i)=>[fields[i],v])));
}
let reference=csv('deployment.csv');
const budget=JSON.parse(fs.readFileSync('tables/training-cost.json','utf8')).total_s;
for(const m of dom.protocol.opts)for(const d of dom.demand.opts)for(const count of ['10','50','100','1000','sunk']){
 dom.protocol.value=m.value;dom.demand.value=d.value;dom.volume.value=count==='sunk'?'100':count;
 dom.fee.value=count==='sunk'?'sunk':'charge';dom.volume.cb();
 let result=c.scoreAt(m.value,+d.value,count==='sunk'?0:budget/Number(count));
 let matches=reference.filter(r=>r.mode===m.value&&r.pct===d.value&&r.million===count);
 if(matches.length!==4||!matches.some(r=>r.build===result.scores[0].b&&r.chosen==='1'))throw Error('wrong optimum');
 for(const score of result.scores){
   let r=matches.find(x=>score.b===x.build);
   if(Math.max(Math.abs(score.pg-r.max_excess_pg_us),Math.abs(score.loss-r.regret_us),Math.abs(score.mean-r.equal_us))>1e-8)throw Error('different costs');
   if(score.worst.placement.reduce((a,b)=>a+b,0)!==12*Number(d.value))throw Error('wrong weight');
 }
 if(/undefined|NaN|Infinity/.test(dom.ranked.innerHTML+dom.penalty.textContent+dom.best.innerHTML+dom.adverse.textContent+dom.assign.innerHTML)||dom.ranked.innerHTML.split('<tr>').length!==5||dom.assign.innerHTML.split('<i ').length!==13)throw Error('wrong render');
 passes++;
}
for(const v of ['0','-100','abc','1000001','']) {dom.volume.value=v;dom.volume.cb();if(dom.ranked.innerHTML)throw Error('invalid input');}
console.log(passes,'robust decisions matched',reference.length,'scores');
let tests=0;
for(const opt of dom.stage.opts){
 dom.stage.value=opt.value;dom.stage.cb();
 for(const metric of ['once','us'])for(const x of [0,20,50,100])for(const b of dom.candidate.opts){
  dom.mode.value=metric;dom.mix.value=x;dom.candidate.value=b.value;dom.mix.cb();
  if(/NaN|undefined|Infinity/.test(dom.bars.innerHTML+dom.cases.innerHTML+dom.top.innerHTML)||!dom.cases.innerHTML.includes('<tr>'))throw Error(opt.value);
  tests++;
 }
}
let lives=0;
const lifetime=csv('khorizon-summary.csv');
const lifeRows=vm.runInNewContext('life',c);
if(lifetime.length!==lifeRows.length)throw Error('Missing lifetime values');
for(const row of lifeRows){
 const r=lifetime.find(x=>x.mode===row.mode&&x.build===row.build&&+x.key===row.key&&+x.n===row.n);
 if(!r||Object.keys(row).some(k=>k==='mode'||k==='build'?r[k]!==row[k]:+r[k]!==row[k]))throw Error('Changed lifetime values');
}
for(const m of dom.lifemode.opts||[])for(const k of dom.lifekey.opts)for(const b of dom.lifebuild.opts)for(const metric of dom.lifecost.opts){
 dom.lifemode.value=m.value;dom.lifekey.value=k.value;dom.lifebuild.value=b.value;dom.lifecost.value=metric.value;dom.lifecost.cb();
 if(/NaN|undefined|Infinity/.test(dom.lifetable.innerHTML+dom.lifenote.textContent)||dom.lifetable.innerHTML.split('<tr>').length!==7)throw Error('life '+b.label+' '+metric.value);
 lives++;
}
console.log(lives,'lifetime states');let maps=0;
for(const opt of dom.leafcase.opts||[]){
 dom.leafcase.value=opt.value;dom.leafcase.cb();
 if(/NaN|undefined|Infinity/.test(dom.leafinfo.innerHTML+dom.leafsummary.textContent)||!dom.leafinfo.innerHTML.includes('<i '))throw Error(opt.value);
 maps++;
}
console.log(maps,'maps');
let on=0;
for(const opt of dom.measured.opts){
 dom.measured.value=opt.value;dom.measured.cb();
 for (const b of dom.tested.opts)for(const pct of dom.sample.opts){
  dom.tested.value=b.value;dom.sample.value=pct.value;dom.tested.cb();
  if(/NaN|undefined|Infinity/.test(dom.observedtable.innerHTML+dom.breakdown.innerHTML+dom.confrows.innerHTML)||!dom.breakdown.innerHTML.includes('<tr>'))throw Error(opt.value);
  if(!dom.bill.hidden){for(const count of ['0','5','100','1000','1000000']){dom.millions.value=count;dom.millions.cb(); if(!dom.balance.innerHTML||/NaN|undefined|Infinity/.test(dom.balance.innerHTML)||dom.balance.innerHTML.split('<tr>').length!==5)throw Error('balance '+b.label+' '+count);}}
  on++;
 }
}
console.log(tests,'states evaluated',dom.stage.opts.length,'series;',on,'measured states',dom.measured.opts.length,'modes');
