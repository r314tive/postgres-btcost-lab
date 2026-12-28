"""Client-side synchronous extended-protocol experiment in the Workbench DB."""
from pathlib import Path
import math,csv,sys,json,statistics as st
from collections import defaultdict
from evidence import require,digest,route

def generate(folder):
    import cases, outcomes,old
    d=Path(folder)
    wire=Path('wire.sql').read_text()
    def sql(name):
        text=outcomes.make(outcomes.histories[name]).decode()
        text=cases.w.once(text,cases.timing.BLOCK+Path('lifecycle.sql').read_text(),wire)
        return text.encode()
    names=['other2','low2','medium2','rare2','hidden2','split2',
           'rare20','wide20','popular20','split20']
    old.write({k+'-pinned-live.sql':sql(k) for k in names},d/'kwire')
    old.write({'moderate2-pinned-live.sql':sql('moderate2')},d/'kwarm')

def analyze(root,out,stage='kwire'):
    d=Path(root)/'results'/stage
    raw=(d/'schedule.json').read_bytes()
    require(digest(raw)==(d/'complete').read_text().strip(),'incomplete wire')
    s=json.loads(raw)
    src=digest(Path('wire.c').read_bytes())
    vals=defaultdict(list)
    meta=[]
    for i,job in enumerate(s['queue']):
        c,arm,b,rep=job
        row=json.loads((d/f'{i:04d}.json').read_bytes())
        wire=row['catalog']['steps']['wire']
        require(wire['n']==160 and wire['warm']==12 and wire['source']==src and wire['libpq']>=190000,job)
        require([t['mode'] for t in wire['tests']]==['generic','auto'],job)
        for t in wire['tests']:
            mode=t['mode']
            plans=[x[0]['Plan'] for x in t['plans']]
            require(len(plans)==2 and all(p['Actual Rows']==1 and p['Actual Loops']==1 for p in plans),job)
            require('Route' not in plans[0],job)
            if b=='native' or (mode=='auto' and b=='kfast'):
                require('Route' not in plans[1],job)
            if 'Route' in plans[1]:
                require(route(plans[0])=='U' and '$1' in plans[1]['Plans'][0]['Index Cond'],job)
            def path(p):
                return route(p) if 'Route' in p or p['Node Type']=='Index Scan' else p['Node Type']
            for prev,after in zip(t['before'],t['after']):
                require(sum(prev)==13 and sum(after)==13+32*160,(job,prev,after))
                if mode=='generic':
                    require(prev==[13,0] and after==[5133,0],job)
                else:
                    require(prev[1]>=5 and after[1]>=prev[1] and after[0]>=prev[0],job)
            meta.append([c,b,rep,mode,path(plans[0]),path(plans[1]),plans[1].get('Decision','unwrapped'),
                         *t['after'][0],*t['after'][1]])
            require(len(t['batches'])==64,job)
            for tx in (0,1):
                for pct in (0,10,50,100):
                    batches=[x for x in t['batches'] if x[:2]==[tx,pct]]
                    require([x[2] for x in batches]==[0,1,1,0,1,0,0,1],job)
                    require(all(0<x[4]<=x[5]<=x[6] and all(math.isfinite(v) and v>0 for v in x[3:]) for x in batches),job)
                    means=[st.mean(x[3] for x in batches if x[2]==a) for a in (0,1)]
                    p95=[st.median(x[5] for x in batches if x[2]==a) for a in (0,1)]
                    vals[c,b,mode,tx,pct].append((*means,means[1]-means[0],*p95))
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    records=[]
    with (out/(stage+'-plans.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','build','rep','mode','plain','probe','choice','plain_generic','plain_custom','probe_generic','probe_custom'])
        writer.writerows(meta)
    with (out/(stage+'.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','build','mode','tx','pct','reference_us','tested_us','paired_delta_us',
                         'ref_block_p95','tested_block_p95'])
        for key,x in sorted(vals.items()):
            require(len(x)==s['reps'],key)
            r=(*key,*map(st.median,zip(*x)))
            records.append(r)
            writer.writerow(r)
    for mode in ('auto','generic'):
        for tx in (0,1):
            for pct in (0,10,50,100):
                line=[]
                for b in s['builds']:
                    z=[r for r in records if r[1:5]==(b,mode,tx,pct)]
                    ref=st.mean(r[5] for r in z)
                    delta=st.mean(r[7] for r in z)
                    line.append((b,round(ref,2),round(delta,3),round(-100*delta/ref,2)))
                print(stage,mode,tx,pct,line)
    import wire_stats
    wire_stats.rollup(out,stage,vals,s['builds'])
    return records
if __name__=='__main__':
    if len(sys.argv)==2:generate(sys.argv[1])
    else:analyze(*sys.argv[1:])
