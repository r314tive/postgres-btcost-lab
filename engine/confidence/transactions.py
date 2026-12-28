"""Separate cost of committing after each query versus groups of 4 and 16."""
from pathlib import Path
import json,csv,sys,statistics as st,math
import evidence as ev
from evidence import require
def build(out):
    import cases, old
    tx=Path('transactions.sql').read_text()
    data={}
    for c,n,m,mode,k in [('rare',1107,0,'fresh',7),('few',992,8,'stale',7),
                         ('dense',1118,532,'stale',7),('medium',760,49,'fresh',7),
                         ('untouched',1009,0,'fresh',6),('many',1190,179,'fresh',7)]:
        src=cases.make(n,m,mode,1,k).decode()
        data[c+'-pinned-live.sql']=src.replace(cases.w.END,tx+cases.w.END,1).encode()
    old.write(data,out)
def analyze(root,out):
    spec,obs=ev.read(root,'ktx',stable=False)
    folder=Path(root)/'results/ktx'
    data={}
    for i,job in enumerate(spec['queue']):
        c,arm,b,rep=job
        d=json.loads((folder/f'{i:04d}.json').read_bytes())
        m=d['catalog']['steps']['txmix']
        require(m['n']==192 and m['after']-m['before']==192*18,job)
        require([(v['key'],v['span']) for v in m['batches']]==[(k,s) for s in (1,16,4,4,16,1,16,1,4) for k in (7,8)],job)
        for k in (7,8):
            for s in (1,4,16):
                values=[v['us'] for v in m['batches'] if v['span']==s and v['key']==k]
                require(len(values)==3 and all(math.isfinite(x) and x>0 for x in values),job)
                data.setdefault((c,k,s,b),[]).append(st.mean(values))
    with (Path(out)/'transactions.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','key','per_commit']+spec['builds'])
        for c,k,s in sorted({i[:3] for i in data}):
            writer.writerow([c,k,s]+[st.median(data[c,k,s,b]) for b in spec['builds']])
    for s in (1,4,16):
        for k in (7,8):
            print(s,k,[(b,round(st.mean([st.median(x) for (a,y,e,v),x in data.items() if y==k and e==s and v==b]),3)) for b in spec['builds']])
if __name__=='__main__':
    if len(sys.argv)==2:build(sys.argv[1])
    else:analyze(*sys.argv[1:])
