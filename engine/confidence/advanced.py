"""Summary for leaf-trace diagnostics, bounded probes, and multiple hot bindings."""
from pathlib import Path
import statistics as st,csv,json
from secondary import getcsv
from analyze import pct
def write(d):
    from report import num,change
    text=[]
    add=text.append
    if (d/'leaves.json').exists():
        new=(d/'pristine-leaves.json').exists()
        data=json.loads((d/('pristine-leaves.json' if new else 'leaves.json')).read_bytes())
        add('### How many leaves did V visit? '+('kpristine' if new else 'kleaves')+'\n')
        if new:add('I recorded the scans before installing diagnostic extensions or counting visible rows. Each SQL prefix through the second control read matched ksparse, kpair or klimitchecks. I mapped leaf links afterwards.\n')
        add('The diagnostic builds log page numbers in `_bt_readpage` and direct calls to `_bt_checkkeys`. I compared both directions of the pageinspect links with pgstatindex counts and checked that a capped walk matched the start of the uncapped one. The table covers the first V probe before heap fetches.\n')
        add('| History | Matches | V leaves | Uncapped visits | Capped | Key checks before → after | Final path |')
        add('|---|---:|---:|---:|---:|---:|---|')
        for c,r in sorted(data.items()):
            x,y=[r['profiles'][k] for k in ('kmap','kmapcap')]
            add(f"| {c} | {x['matches']} | {x['leaves']} | {x['leaf_visits']} | {y['leaf_visits']} | {x['tests']} → {y['tests']} | {y['path']} |")
        add('')
        x=data['h20k4096']['profiles']['kmap']
        y=data['h20k4096']['profiles']['kmapcap']
        add('At 4,096 prefixes the uncapped scan made '+str(x['starts'])+' primitive starts and '+str(x['hops'])+' lateral moves. The capped counts were '+str(y['starts'])+' and '+str(y['hops'])+'. Refreshing statistics in i20kfresh prevented the wrapper. In decoy the early match belonged to another row. The requested one came later.\n')
    if (d/'kmany.csv').exists():
        rows=getcsv(d,'kmany.csv')
        add('### How many choices should I keep? kmany\n')
        add('Within one transaction I alternated keys with concurrent uncommitted changes. Each entry allows seven reuses with matching parameters, indexes and snapshot fields. Both builds cap B-tree work. This table uses only updated keys. See kmany.csv for all six shares.\n')
        add('| Keys | PG | One slot | Four slots | U skipped, one | U skipped, four | Four vs PG |')
        add('|---:|---:|---:|---:|---:|---:|---:|')
        for n in (1,2,3,4,5,8):
            z={r['build']:r for r in rows if r['case']=='set'+str(n) and int(r['pct'])==100}
            times=[float(z[b]['us']) for b in ('native','kbound','kcache')]
            rates=[float(z[b]['bypass_U_pct']) for b in ('kbound','kcache')]
            add('| '+str(n)+' | '+' | '.join(num(u) for u in times)+' | '+' | '.join(num(u,1)+'%' for u in rates)+' | '+change(pct(times[0],times[2]))+' |')
        add('')
    for stage,b in [('kwire','kauto'),('kwirelimit','kcache')]:
        if not (d/(stage+'-summary.csv')).exists():continue
        rows=getcsv(d,stage+'-summary.csv')
        meta=getcsv(d,stage+'-plans.csv')
        title='continuation check' if stage=='kwire' else 'limit and four slots'
        add('### Client in auto mode, '+title+' · '+stage+'\n')
        if stage=='kwirelimit':
            add('I used eight cases and four rounds including sparse prefixes, a newly frequent value and a cheap V. The cases differ from kwire. Each build runs identical SQL with selection enabled and disabled.\n')
        add('| Calls per transaction | Key 7 | PG, µs | Test, µs | vs PG | Paired saving | Paired interval | A/A | Losses ≥5% |')
        add('|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
        for tx in ('0','1'):
            for q in (0,10,50,100):
                cells={x['build']:x for x in rows if x['tx']==tx and x['mode']=='auto' and int(x['pct'])==q}
                z=cells[b]
                def f(k):return float(z[k])
                add(f"| {160 if tx=='1' else 1} | {q}% | {num(f('native_us'))} | {num(f('tested_us'))} | {change(f('versus_native'))} | {change(f('paired_gain'))} | {change(f('paired_low'))} … {change(f('paired_high'))} | {change(float(cells['native']['paired_gain']))} | {z['lost5']} / {z['scenarios']} |")
        add('')
        add('I resampled paired rounds 1,500 times within each equally weighted history. Losses use the within-session difference per history. For separate builds and forced generic plans see '+stage+'-summary.csv.\n')
    return '\n'.join(text)


def phases(d):
    from report import num
    text=[]
    add=text.append
    rows=getcsv(d,'kdiff.csv')
    summary=getcsv(d,'kdiff-summary.csv')
    modes={'sync':'Sequential','pipeline':'Pipeline','spi':'SPI loop'}
    add('### The same plan through three interfaces, kdiff\n')
    add('I turned kauto on and off in one session on six kwire cases, with four new clusters per build and history. Each transaction has 256 calls. BEGIN and COMMIT are outside the timer. Only kphase, kdiff and kmechanism use the timing extension. Executor time covers start, run, finish and end. CPU time covers the backend over the block. The measures overlap.\n')
    add('Signed values are changes in µs per call when enabling selection. A negative value saves time. A/A uses unmodified PostgreSQL. Pipeline and SPI values divide a block by 256. A single reply can take longer.\n')
    add('| Key | Method | Client off | Client on | Δ client | Δ executor | Δ CPU | Δ client A/A |')
    add('|---:|---|---:|---:|---:|---:|---:|---:|')
    def item(b,k,m):
        return next(r for r in summary if (r['build'],r['key'],r['mode'])==(b,str(k),m))
    def diff(x):
        return ('+' if float(x)>0 else '')+num(float(x))
    for k in (7,8):
        for m,name in modes.items():
            r=item('kauto',k,m)
            add('| '+str(k)+' | '+name+' | '+' | '.join(num(float(r[f])) for f in ('off_elapsed','on_elapsed'))+' | '+' | '.join(diff(r[f]) for f in ('delta_elapsed','delta_executor','delta_cpu'))+' | '+diff(item('native',k,m)['delta_elapsed'])+' |')
    add('')
    add('For key 7 these are U searches and TIDs actually passed to the executor per synchronous call with selection on. A scan can read the first batch from U and then return only V TIDs.\n')
    add('| Case | U searches | U TIDs | V TIDs | Δ sync | Δ pipeline | Δ SPI | Δ sync ExecutorRun |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|')
    for case in sorted({r['case'] for r in rows}):
        z={r['mode']:r for r in rows if r['build']=='kauto' and r['case']==case and r['key']=='7'}
        s=z['sync']
        add('| '+case+' | '+' | '.join(num(float(s[f]),3) for f in ('on_u_scans','on_u_tids','on_v_tids'))+' | '+' | '.join(diff(z[m]['delta_elapsed']) for m in modes)+' | '+diff(s['delta_run'])+' |')
    add('')
    return '\n'.join(text)
