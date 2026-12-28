"""Additional validation and mixture results from the printed tables."""
import json,csv,statistics as st
from pathlib import Path
from analyze import pct
def getcsv(d,f):
    with (d/f).open() as fp:return list(csv.DictReader(fp))
def mixture(d,stage,b):
    from report import change
    data=json.loads((d/(stage+'-mix.json')).read_bytes())
    vals=data['by_total_percentage_points'][b]
    desc=[]
    add=desc.append
    add('I enumerated 46,656 assignments of the measured shares across six equally busy histories. Some histories can receive more lookups of long version chains. I compare with the same assignment on PostgreSQL.\n')
    add('| Overall share | Worst | Equal shares | Best | Assignments |')
    add('|---:|---:|---:|---:|---:|')
    for p in (5,10,25,50):
        v=vals[str(6*p)]
        add('| '+str(p)+'% | '+' | '.join(change(v[z]) for z in ('worst','equal','best'))+' | '+str(v['n'])+' |')
    v=vals['60']
    def options(key):
        return ', '.join(c+' '+str(x)+'%' for c,x in zip(data['order'],v[key]) if x)
    add('\nAt 10% overall the worst assignment is '+options('worst_pct')+'. The best is '+options('best_pct')+'. The other histories receive no requests for long chains. These are attainable limits on the observed medians. Sampling uncertainty is separate.\n')
    return '\n'.join(desc)
def followup(d,rows):
    from report import num,change,labels
    desc=[]
    add=desc.append
    if (d/'kstream-mix.json').exists():
        add('### Is the average share enough? kstream\n')
        add(mixture(d,'kstream','kproof'))
        stream=getcsv(d,'stream.csv')
        def rate(c):
            return float(next(r['bypass_U_pct'] for r in stream if r['build']=='kproof' and int(r['pct'])==100 and r['case']==c))
        add('With only updated keys, rare skipped '+num(rate('rare'),2)+'% of U searches and dual skipped '+num(rate('dual'),2)+'%. Alternating two keys evicts them from a single slot. The gain for one repeated value can disappear.\n')
    if (d/'kmixed.csv').exists():
        add('### Wrapper cost in a stream, kmixed\n')
        stream=getcsv(d,'kmixed.csv')
        add('I ran the same six queries in six new rounds. The lighter wrapper passes through the child slot. The simpler rule checks U ≥ 384, V ≤ 128 and continuation. All three builds limit reuse.\n')
        add('| Updated keys | PG | Continuation | Lighter wrapper | Two thresholds | Lighter wrapper saving |')
        add('|---:|---:|---:|---:|---:|---:|')
        for q in (0,5,10,25,50,100):
            vals=[st.mean(float(r['us']) for r in stream if int(r['pct'])==q and r['build']==b) for b in ('native','kproof','kfast','ksimple')]
            add('| '+str(q)+'% | '+' | '.join(num(v) for v in vals)+' | '+change(pct(vals[0],vals[2]))+' |')
        add('')
        add(mixture(d,'kmixed','kfast'))
    if (d/'kwire.csv').exists():
        wire=getcsv(d,'kwire.csv')
        meta=getcsv(d,'kwire-plans.csv')
        add('### What reaches the client? kwire\n')
        add('Ten histories, six clusters per build. A synchronous libpq client uses one Unix socket per cluster. I prepared the same SQL under two names. Each condition and arm has four blocks. The timer includes parameters, replies and row checks. I used autocommit or included BEGIN and COMMIT once per 160 calls. Connection, preparation and warm-up are outside the timer.\n')
        auto=[r for r in meta if r['mode']=='auto' and r['build']=='kauto']
        used=[r for r in auto if r['choice']!='unwrapped']
        add('In auto mode the experimental node appeared in '+str(len(used))+' of '+str(len(auto))+' warmed kauto plans. With selection enabled I counted '+str(sum(int(r['probe_generic']) for r in auto))+' generic and '+str(sum(int(r['probe_custom']) for r in auto))+' custom executions, including warm-up and EXPLAIN.\n')
        add('The paired estimate averages median differences within one connection over histories. The other estimate compares medians on separate builds. A/A compares two names for the query on unmodified PostgreSQL.\n')
        add('| Plan | Calls per transaction | Key 7 | PG, µs | kauto, µs | Paired saving | vs PG | A/A |')
        add('|---|---:|---:|---:|---:|---:|---:|---:|')
        for mode,txt in [('generic','Generic')]:
            for tx in (0,1):
                for weight in (0,10,50,100):
                    def avg(b,col):
                        return st.mean(float(x[col]) for x in wire if x['build']==b and x['mode']==mode and int(x['tx'])==tx and int(x['pct'])==weight)
                    def paired(b):
                        return -100*avg(b,'paired_delta_us')/avg(b,'reference_us')
                    base=avg('native','tested_us')
                    test=avg('kauto','tested_us')
                    add(f"| {txt} | {160 if tx else 1} | {weight}% | {num(base)} | {num(test)} | {change(paired('kauto'))} | {change(pct(base,test))} | {change(paired('native'))} |")
        add('')
        add('Compare small differences with A/A and both estimates. Opposite signs or results close to A/A leave the order open. This test used a local synchronous client on one VM.\n')
    return '\n'.join(desc)
