"""Same-backend paired measurements; confirm no cross-arm plan replacement."""
from pathlib import Path
import math,sys,csv,json,statistics as st
from evidence import digest,require,route
def write(dest):
    import cases,old,challenge
    matrix={
        'cold':(1110,0,'fresh',1,6),'low':(288,0,'fresh',1,7),
        'moderate':(553,0,'fresh',1,7),'mid':(823,9,'stale',1,7),
        'hot':(1006,0,'fresh',1,7),'few':(1158,8,'stale',1,7),
        'some':(1112,78,'fresh',1,7),'pop':(1151,529,'fresh',1,7),
        'hidden':(1117,489,'stale',1,7),'skip':(1173,490,'stale',32,7)}
    inputs={k:cases.make(*v).decode() for k,v in matrix.items()}
    for k,t in [('single',1),('multiple',64)]:
        inputs[k]=challenge.program(1166,9 if t==1 else 509,t).decode().replace(Path('lifecycle.sql').read_text(),'')
    block=Path('cross.sql').read_text()
    old.write({k+'-pinned-live.sql':cases.w.once(v,cases.timing.BLOCK,block).encode() for k,v in inputs.items()},dest)
    Path('kcross.json').write_bytes((json.dumps(matrix|{'single':[1166,9,'drift',1,7],'multiple':[1166,509,'drift',64,7]},indent=1)+'\n').encode())
def compare(root,dest):
    d=Path(root)/'results/kcross'
    raw=(d/'schedule.json').read_bytes()
    require(digest(raw)==(d/'complete').read_text().strip(),'incomplete cross')
    s=json.loads(raw)
    records={}
    for i,job in enumerate(s['queue']):
        c,arm,b,rep=job
        r=json.loads((d/f'{i:04d}.json').read_bytes())
        steps=r['catalog']['steps']
        block=steps['cross']
        require(block['n']==384 and block['warm']==32 and len(block['batches'])==16,job)
        for tag in ('plain7','plain8','plaincheck'):
            p=steps[tag][0]['Plan']
            require(route(p)=='U' and p['Node Type']=='Index Scan' and p['Actual Rows']==1,(job,tag))
        for key in (7,8):
            rows=[q for q in block['batches'] if q['key']==key]
            require(''.join('A' if x['arm']=='plain' else 'B' for x in rows)=='ABBABAAB',job)
            for x in rows:
                require(x['arm'] in ('plain','probe') and x['us']>0 and math.isfinite(x['us']),job)
                if x['arm']=='plain' or b=='native' or key==8:
                    require(x['u']==384 and x['v']==0,(job,x))
            a,z=[st.mean(x['us'] for x in rows if x['arm']==label) for label in ('plain','probe')]
            records.setdefault((c,b,key),[]).append((a,z,z-a))
    dest=Path(dest)
    dest.mkdir(exist_ok=True,parents=True)
    with (dest/'cross.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','build','key','reference_us','tested_us','paired_delta_us','paired_gain_pct'])
        for (c,b,k),xs in sorted(records.items()):
            require(len(xs)==s['reps'],c)
            a,z,delta=map(st.median,zip(*xs))
            writer.writerow([c,b,k,a,z,delta,st.median(100*(1-y/x) for x,y,_ in xs)])
    for k in (7,8):
        for b in s['builds']:
            values=[xs for (c,build,key),xs in records.items() if b==build and k==key]
            ref=st.mean(st.median(x[0] for x in xs) for xs in values)
            delta=st.mean(st.median(x[2] for x in xs) for xs in values)
            print(k,b,round(ref,3),round(delta,3),round(-100*delta/ref,2))
if __name__=='__main__':
    if len(sys.argv)==2:write(sys.argv[1])
    else:compare(*sys.argv[1:])
