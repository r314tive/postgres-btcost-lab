// Optional Node.js check of the trusted local HTML. No browser or network.
'use strict';
const fs = require('node:fs'), vm = require('node:vm');
const assert = require('node:assert/strict');
const html = fs.readFileSync('compare.html', 'utf8');
assert(!/https?:\/\/|<script\s+src|\bfetch\(|\bXMLHttpRequest\b/.test(html));
const fields = {};
for (const [,id] of html.matchAll(/id="(\w+)"/g)) {
  fields[id] = {
    id, opts: [], tBodies: [{}],
    replaceChildren() { this.opts = []; },
    add(o) { if (!this.opts.length) this.value = o.value; this.opts.push(o); }
  };
}
fields.data.textContent = html.match(/id="data">([^<]+)<\/script>/)[1];
Object.assign(fields.volume, {valueAsNumber:100, validity:{valid:true}});
fields.pct.value='100';
fields.key.value='7';
fields.calls.value='1';
fields.kind.value='warm';
const context = {
  document: {
    getElementById: id=>fields[id],
    querySelectorAll: type=>[...html.matchAll(/<select id="(\w+)"/g)].map(m=>fields[m[1]])
  },
  Option: function(text,value){ this.text=text; this.value=String(value); }
};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0], context);

function csv(path) {
  const [header,...lines] = fs.readFileSync(path,'utf8').trim().split(/\r?\n/);
  const keys = header.split(',');
  return lines.map(line=>Object.fromEntries(line.split(',').map((x,i)=>[keys[i],x])));
}
function table(id) {
  const raw = fields[id].tBodies[0].innerHTML;
  assert(!/NaN|Infinity|undefined/.test(raw));
  return [...raw.matchAll(/<tr>(.*?)<\/tr>/g)].map(r=>
    [...r[1].matchAll(/<td[^>]*>([^<]*)<\/td>/g)].map(x=>x[1]));
}
function close(s,x,eps=0.005001) {
  const n = parseFloat(s.replaceAll(',',''));
  assert(Math.abs(n-x)<eps, s+' vs '+x);
}
let n = 0;
const roots = ['tables/', 'repeat/tables/'];
assert.equal(roots.length,fields.run.opts.length);
assert.equal(fields.pair.opts.length,10);
for(const [i,root] of roots.entries()) {
  fields.run.value = String(i);
  const bills = csv(root+'payback.csv');
  for(const kind of ['warm','short']) {
    fields.kind.value=kind;
    fields.kind.onchange();
    const group = kind==='warm' ? ['mode','pct'] : ['mode','key','calls'];
    for(const row of csv(root+kind+'-diff.csv')) {
      for(const field of group) fields[field].value=row[field];
      fields.pair.value=row.baseline+'/'+row.build;
      assert(fields.mode.opts.some(x=>x.value===row.mode));
      fields.pair.onchange();
      const [,x,y,gain] = table('rates')[i];
      close(x,row.baseline_us);
      close(y,row.tested_us);
      close(gain,row.gain_pct);
      const intervals=[...fields.interval.textContent.matchAll(/([+-][\d,.]+)% to ([+-][\d,.]+)%/g)];
      assert.equal(intervals.length,2);
      close(intervals[i][1],row.low);
      close(intervals[i][2],row.high);
      const cases=table('history');
      assert.equal(cases.length,+row.cases);
      assert.equal(cases[0][0],row.worst);
      close(cases[0][3],row.worst_pct);
      const bill = bills.find(b=>b.baseline===row.baseline&&b.build===row.build&&
        (kind==='short'||b.mode===row.mode&&b.pct===row.pct));
      const delta=+row.saved_us, fee=+bill.setup_s;
      const [,net,calls]=table('totals')[i];
      close(net,kind==='warm'?bill.at_100M_s:100*delta-fee,0.050001);
      if(delta<=0) assert.equal(calls,'No saving');
      else if(fee===0) assert.equal(calls,'From the start');
      else {
        const breakeven=1e6*(kind==='warm'?bill.break_even_million:fee/delta);
        close(calls,breakeven,breakeven*0.005001);
      }
      for(const volume of [0,1.25,1000000,100]){
        fields.volume.valueAsNumber=volume;
        fields.volume.oninput();
        close(table('totals')[i][1],volume*delta-fee,0.050001);
      }
      n++;
    }
  }
}
fields.volume.valueAsNumber=NaN;
fields.volume.oninput();
assert(fields.bill.textContent.startsWith('Enter a number'));
assert.equal(table('totals')[0][1],'—');
assert.equal(n,roots.length*400);
console.log('Checked',n,'comparisons against the saved CSV files');
