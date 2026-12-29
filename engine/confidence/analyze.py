"""Reproduce the trained gate and compare paired Workbench results."""
import collections,csv,json,math,random,statistics as st,sys
from pathlib import Path
import evidence as ev
from replay_math import ordered_sum
from evidence import require
import fit

def gate(p,model,guard=False):
    u,v=p['First TIDs'],p['V TIDs']
    if u<=1:
        require(p['Decision']=='small or unavailable U' and p['Route']=='U' and v==-1,'trivial')
        return
    row=fit.cell(u,1)
    if row is None or max(model['grid'][row[0]])<model['threshold']:
        require(p['Decision']=='abstain before V' and p['Route']=='U' and v==-1,'early abstention')
    elif guard and p['MCV veto']:
        require(p['Decision']=='abstain on frequent value' and p['Route']=='U' and v==-1,'MCV')
    else:
        require(v>0,'unobserved V')
        i,j=fit.cell(u,v)
        score=model['grid'][i][j]
        route='V' if score>=model['threshold'] else 'U'
        require(p['Confidence bp']==score and p['Route']==route,'score mismatch')
        require(p['Decision']==('confident V' if route=='V' else 'abstain after V'),'wrong fallback')

def pct(a,b):
    return 100*(1-b/a)
def finalstage(root,name,model,partial=False):
    spec,obs=ev.read(root,name,partial=partial,stable=name not in ("kfollow","kcounter","kproofset","kspot","kpair","kheld","ksparse","klimit","kcapreplay","kfrontier"))
    builds=spec['builds']
    cases=sorted(set(c for c,r,k in obs))
    rows=[]
    for case in cases:
        for key in [7,8]:
            groups=[obs.get((case,r,key),{}) for r in range(spec['reps'])]
            if partial and any(len(g)!=len(builds) for g in groups):continue
            require(all(len(g)==len(builds) for g in groups),'unpaired')
            row=dict(stage=name,case=case,key=key,rounds=len(groups),variants={})
            for b in builds:
                series=[g[b] for g in groups]
                plans=[s['plan'] for s in series]
                for p in plans:
                    if b=='kloose' and 'Route' in p:
                        gate(p,dict(model,threshold=1000))
                    if b in ('kgate','kguard') and 'Route' in p:
                        gate(p,model,b=='kguard')
                    if b=='khint' and 'Route' in p:
                        expect='V' if p['First TIDs']>1 and not p['MCV veto'] else 'U'
                        require(p['Route']==expect,'MCV route')
                def single(f,d=None):
                    values={p.get(f,d) for p in plans}
                    require(len(values)==1,(case,b,f,values))
                    return values.pop()
                path={s['path'] for s in series}
                require(len(path)==1,(case,b,'unstable route'))
                times=[s['us'] for s in series]
                once=[s['once'] for s in series]
                row['variants'][b]=dict(path=path.pop(),decision=single('Decision','unwrapped'),
                    score=single('Confidence bp',-1),u=single('First TIDs',-1),v=single('V TIDs',-1),
                    us=st.median(times),once=st.median(once),raw=times,cycles=once,
                    buffers=st.median(s['b'] for s in series),
                    reads=sum(p['Shared Read Blocks'] for p in plans))
            rows.append(row)
    return rows

def metrics(rows,base,candidate,field='us',sample=0):
    def val(r,b):return r['variants'][b][field]
    a=[val(r,base) for r in rows]
    b=[val(r,candidate) for r in rows]
    diff=list(map(pct,a,b))
    worst=diff.index(min(diff))
    unit=sum(len(r['variants'][base]['raw']) for r in rows)
    d=dict(n=len(rows),baseline=base,variant=candidate,field=field,baseline_us=st.mean(a),
        candidate_us=st.mean(b),gain=pct(ordered_sum(a),ordered_sum(b)),saved_us=st.mean(a)-st.mean(b),
        wins5=sum(x>=5 for x in diff),losses5=sum(x<=-5 for x in diff),
        worst=rows[worst]['case'],worst_gain=min(diff),paired_rounds=unit)
    if sample:
        # Keep the distribution of test cases fixed. Bootstrap paired rounds
        # within each design, preserving build order pairs in each draw.
        rnd=random.Random(7419)
        dist=[]
        f='raw' if field=='us' else 'cycles'
        pairs=[(r['variants'][base][f],r['variants'][candidate][f]) for r in rows]
        for _ in range(sample):
            x=y=0.
            for left,right in pairs:
                idx=rnd.choices(range(len(left)),k=len(left))
                x+=st.median(left[i] for i in idx)
                y+=st.median(right[i] for i in idx)
            dist.append(pct(x,y))
        dist.sort()
        d['range95']=[dist[int(sample*.025)],dist[int(sample*.975)]]
    return d

def export(rows,out):
    out.mkdir(exist_ok=True,parents=True)
    (out/'measurements.json').write_bytes((json.dumps(rows,indent=1)+'\n').encode())
    with (out/'latency.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['stage','case','key','rounds','build','route','reason','first_u','first_v','confidence_bp','buffers','warm_us','new_plan_us','warm_gain_pct','new_plan_gain_pct'])
        for r in rows:
            native=r['variants']['native']
            for b,x in r['variants'].items():
                writer.writerow([r['stage'],r['case'],r['key'],r['rounds'],b,x['path'],x['decision'],x['u'],x['v'],x['score'],x['buffers'],round(x['us'],4),round(x['once'],4),round(pct(native['us'],x['us']),2),round(pct(native['once'],x['once']),2)])
    summary=[]
    for stage in sorted({r['stage'] for r in rows}):
        for key in (7,8):
            sample=[r for r in rows if r['stage']==stage and r['key']==key]
            builds=sample[0]['variants']
            for field in ('us','once'):
                for base in ('native','khint','ksimple','kcache','ksmall'):
                    if base not in builds:continue
                    for b in builds:
                        if base=='ksimple' and b!='kfast':continue
                        if base=='kcache' and b not in ('kline','ksmall'):continue
                        if base=='ksmall' and b!='kline':continue
                        if b==base or b=='native' or base=='khint' and b=='kstock':continue
                        data=metrics(sample,base,b,field,3000 if b in ('kgate','kguard','kmemory','klease','kproof','kfast','ksimple','kauto','kbound','kcache','ksmall','kline') and base in ('native','ksimple','kcache','ksmall') else 0)
                        summary.append(dict(stage=stage,key=key,**data))
                        print(stage,key,field,base,b,round(data['gain'],2),data['wins5'],data['losses5'],data['worst'],round(data['worst_gain'],1))
    (out/'summary.json').write_bytes((json.dumps(summary,indent=1)+'\n').encode())
if __name__=='__main__':
    root=Path(sys.argv[1])
    model=fit.fit(root)
    require(fit.header(model)==Path('model.h').read_text(),'wrong fitted model')
    rows=[row for s in sys.argv[3:] for row in finalstage(root,s,model)]
    export(rows,Path(sys.argv[2]))
