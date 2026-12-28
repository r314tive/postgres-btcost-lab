"""Instrument the same named statements inside the backend and from libpq."""
import json, csv, sys, statistics as st, math
from pathlib import Path
from collections import defaultdict
from evidence import require, digest, route

def generate(folder):
    import old
    folder=Path(folder)
    names={'rare2','rare20','medium2','hidden2','other2','split2'}
    sql={p.name:p.read_bytes().replace(b'lab/conf/wire"',b'lab/conf/phaseclient"').replace(b'STEP wire',b'STEP phases')
         for p in (folder/'kwire').glob('*.sql') if p.name.split('-')[0] in names}
    require(len(sql)==len(names) and all(b'STEP phases' in v and b'lab/conf/phaseclient"' in v for v in sql.values()),'phase SQL')
    old.write(sql,folder/'kphase')
    old.write({k:v.replace(b'lab/conf/phaseclient',b'lab/conf/diffclient') for k,v in sql.items()}, folder/'kdiff')

MODES = ('sync','pipeline','spi')
METRICS = ('elapsed','executor','start','run','finish','end','cpu','voluntary','u_scans','v_scans','u_tids','v_tids')
def metrics(batch,n):
    _,_,_,elapsed,phase,*work=batch
    starts,ends,*part,cpu,switches=phase
    require(starts==ends==n and len(part)==len(work)==4,batch)
    require(all(math.isfinite(x) and x>=0 for x in [elapsed,*phase,*work]) and elapsed>0 and cpu>0,batch)
    require(all(isinstance(x,int) for x in [*phase,*work]),batch)
    return [elapsed, sum(part)/(1000*n),*[t/(1000*n) for t in part],cpu/(1000*n),switches/n,*[w/n for w in work]]

def save(out,name,rows):
    with (Path(out)/name).open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def normalized(batch):
    require(len(batch)==10 and len(batch[9])==4,batch)
    require(all(isinstance(x,int) and x>=0 for x in batch[9]),batch)
    work=[a-b for a,b in zip(batch[5:9],batch[9])]
    require(min(work)>=0,batch)
    return batch[:5]+work

def analyze(root,out,stage='kdiff'):
    d=Path(root)/'results'/stage
    corrected=stage!='kphase'
    client='diffclient' if corrected else 'phaseclient'
    columns=METRICS if corrected else METRICS[:-4]
    raw=(d/'schedule.json').read_bytes()
    require(digest(raw)==(d/'complete').read_text().strip(),'incomplete phase diagnostics')
    schedule=json.loads(raw)
    require(len(schedule['sql'])==6 and schedule['reps']==4 and schedule['builds']==(['native','kcache','kpool','kplus'] if stage=='kmechanism' else ['native','kauto']),'design')
    src=digest(b''.join(Path(n).read_bytes() for n in ('wire.c','phase.c',client+'.c')))
    if (Path(root)/'sql/kwire').is_dir():
        for name,h in schedule['sql'].items():
            data=(Path(root)/'sql/kwire'/name).read_bytes().replace(b'lab/conf/wire"',b'lab/conf/phaseclient"').replace(b'STEP wire',b'STEP phases')
            if corrected:data=data.replace(b'lab/conf/phaseclient',b'lab/conf/diffclient')
            require(digest(data)==h,name)
    vals=defaultdict(list)
    for i,job in enumerate(schedule['queue']):
        c,arm,b,rep=job
        row=json.loads((d/f'{i:04d}.json').read_bytes())
        x=row['catalog']['steps']['phases']
        n=x['n']
        require(n==256 and x['source']==src and len(x['batches'])==48,job)
        require(len(x['before'])==len(x['after'])==len(x['plans'])==2,job)
        paths=[route(p[0]['Plan']) for p in x['plans']]
        require(paths[0]=='U' and 'Route' not in x['plans'][0][0]['Plan'],job)
        require(('Route' in x['plans'][1][0]['Plan'])==(b in ('kauto','kcache','kplus')),job)
        for a,p in enumerate(x['plans']):
            require(x['before'][a]==[8,5] and x['after'][a]==[8+24*n,5],(job,x['before'],x['after']))
            require(p[0]['Plan']['Actual Loops']==p[0]['Plan']['Actual Rows']==1,job)
        order=[[m,a,k] for k in (7,8) for j,a in enumerate((0,1,1,0,1,0,0,1)) for m in ((j+t)%3 for t in range(3))]
        require([v[:3] for v in x['batches']]==order,job)
        for m,label in enumerate(MODES):
            for k in (7,8):
                av=[]
                for a in (0,1):
                    blocks=[v for v in x['batches'] if v[:3]==[m,a,k]]
                    if corrected:blocks=[normalized(v) for v in blocks]
                    for v in blocks:
                        if not corrected:continue
                        route_used=paths[a] if k==7 else 'U'
                        require((v[7]>0)==(route_used=='U') and (v[8]>0)==(route_used=='V'),(job,k,v,paths))
                        if a==0 or b in ('native','kpool') or k==8:
                            require(v[5]==n and v[6]==0,(job,k,v))
                    av.append([st.mean(z) for z in zip(*(metrics(v,n)[:len(columns)] for v in blocks))])
                delta=[bval-aval for aval,bval in zip(*av)]
                vals[c,b,label,k].append(av[0]+av[1]+delta)
    fields=[a+'_'+m for a in ('off','on','delta') for m in columns]
    rows=[]
    for (c,b,mode,key),cases in sorted(vals.items()):
        require(len(cases)==4,(c,b,mode,key))
        row=dict(case=c,build=b,mode=mode,key=key,rounds=len(cases))
        row.update(zip(fields,map(st.median,zip(*cases))))
        rows.append(row)
    summary=[]
    for b in schedule['builds']:
        for k in (7,8):
            for mode in MODES:
                group=[r for r in rows if (r['build'],r['mode'],r['key'])==(b,mode,k)]
                require(len(group)==6,(b,mode,k))
                item=dict(build=b,mode=mode,key=k,scenarios=len(group))
                item.update({col:st.mean(r[col] for r in group) for col in fields})
                summary.append(item)
                print(stage,b,k,mode,[(f,round(item['delta_'+f],3)) for f in ('elapsed','executor','cpu','voluntary')])
    save(out,stage+'.csv',rows)
    save(out,stage+'-summary.csv',summary)
    return rows

if __name__=='__main__':
    if len(sys.argv)==2:generate(sys.argv[1])
    else:analyze(*sys.argv[1:])
