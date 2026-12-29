"""Measure how often each path actually ran in subsequent SPI calls."""
from pathlib import Path
from statistics import median
import csv,sys,json
import evidence as ev
from replay_math import ordered_sum
from evidence import require
import analyze,fit

def run(root,output,name="kfollow"):
    # The first EXPLAIN is not a prediction of which path every repetition took.
    spec,obs=ev.read(root,name,stable=False)
    m=fit.fit(root)
    rates=[]
    import linear
    price=linear.train(m)
    for (c,r,k),g in obs.items():
        if 'kfast' in g and 'kproof' in g:
            for field in ('First TIDs','V TIDs','Decision','Route','Confidence bp','MCV veto'):
                require(g['kfast']['plan'].get(field)==g['kproof']['plan'].get(field),(c,k,r,field))
            counters=('u_scans','v_scans','u_tids','v_tids')
            for x,y in zip(g['kfast']['bench']['batches'],g['kproof']['bench']['batches']):
                require(all(x[q]==y[q] for q in counters),(c,r,k,'different routes'))
        for b,o in g.items():
            p=o['plan']
            model=dict(m,grid=[[10000,10000,0]]*3) if b in ('ksimple','ksmall') else m
            if 'Route' in p and b in ('kguard','kmemory','klease','kproof','kfast','ksimple','kauto','kbound','kcache','ksmall','kline'):
                if b=='kline':
                    first,second,why=p['First TIDs'],p['V TIDs'],p['Decision']
                    if first<384 or not linear.admit(price,first,1):
                        require(second==-1 and p['Route']=='U' and why in ('abstain before V','small or unavailable U'),(c,first,why))
                    elif second>0:
                        ok=linear.admit(price,first,second)
                        require(p['Confidence bp']==(10000 if ok else 0),(c,second))
                        require((p['Route']=='V')==(ok and why not in ('V work limit','extra V batch')),(c,why))
                        require(why in ('confident V','abstain after V','extra V batch','V work limit'),(c,why))
                    else:
                        require(p['Route']=='U' and why in ('V work limit','abstain on frequent value','empty or unavailable V'),(c,why))
                elif b in ('kbound','kcache','ksmall') and p['Decision']=='V work limit':
                    require(p['Route']=='U' and p['First TIDs']>=(384 if b=='ksmall' else 640) and p['V TIDs']>=0,'bad cutoff')
                    if p['V TIDs']>0:
                        analyze.gate(dict(p,Route='V',Decision='confident V'),model,True)
                elif b in ('kproof','kfast','ksimple','kauto','kbound','kcache','ksmall','kline') and p['Decision']=='extra V batch':
                    require(p['Route']=='U' and p['Confidence bp']>=m['threshold'],'invalid proof fallback')
                    analyze.gate(dict(p,Route='V',Decision='confident V'),model,True)
                else:
                    analyze.gate(p,model,True)
            bench=o['bench']
            batches=[x for x in bench['batches'] if x['key']==k]
            n=bench['n']*len(batches)
            u=sum(z['u_scans'] for z in batches)
            v=sum(z['v_scans'] for z in batches)
            ut=sum(z['u_tids'] for z in batches)
            vt=sum(z['v_tids'] for z in batches)
            require(0<=u<=n and 0<=v and ut+vt>=n,(c,k,b,'unaccounted rows',u,v,ut,vt))
            if b not in ('klease','kproof','kfast','ksimple','kauto','kbound','kcache','ksmall','kline') and o['path']=='U':require(u==n,(c,k,b,u))
            if b not in ('kmemory','klease','kproof','kfast','ksimple','kauto','kbound','kcache','ksmall','kline') or k==8:
                require((vt>0)==(o['path']=='V') and (ut>0)==(o['path']=='U'),(c,r,k,b))
            rates.append(dict(case=c,key=k,rep=r,build=b,n=n,u_searches=u,v_searches=v,u_tids=ut,v_tids=vt,
                bypass_pct=100*(n-u)/n,ms_total=ordered_sum(z['us']*bench['n']/1000 for z in batches)))
    output=Path(output)
    output.mkdir(exist_ok=True,parents=True)
    with (output/(name+'-routes.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rates[0]))
        writer.writeheader()
        writer.writerows(rates)
    return rates
if __name__=='__main__':
    data=run(sys.argv[1],sys.argv[2])
    print([(r['case'],round(r['bypass_pct'],1),r['v_searches']) for r in data if r['rep']==0 and r['build']=='klease' and r['key']==7])
