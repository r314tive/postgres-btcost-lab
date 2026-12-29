"""Untimed controls and paired client + factorial estimates. No PG required."""
import csv,json,random,math,statistics as st,sys
from collections import defaultdict
from pathlib import Path
from replay_math import ordered_sum
from evidence import digest,require,route
from phases import save
from wire_stats import med

BUILDS=('native','kcache','kpool','kplus')
MODES=('autocommit','sequential','pipe8','pipe120')
SHARES=(0,10,50,100)
def pool(b):
    return b in ('kpool','kplus','kplusassert','kfixed','klinear')
def check_storage(x,b,why,active=False):
    require(len(x)==3 and all(isinstance(z,int) and z>=0 for z in x),(why,x))
    n,size,blocks=x
    if not pool(b):
        require(x==[0,0,0],(why,x))
    elif active:
        require(n>=3 and size>=3*49152,(why,x))
    else:
        require(n<=2 and n*49152<=size<=n*50176 and blocks==0,(why,x))

def read(root,stage):
    d=Path(root)/'results'/stage
    raw=(d/'schedule.json').read_bytes()
    require(digest(raw)==(d/'complete').read_text().strip(),'incomplete '+stage)
    s=json.loads(raw)
    for i,job in enumerate(s['queue']):
        r=json.loads((d/f'{i:04d}.json').read_bytes())
        require([r[k] for k in ('case','arm','build','rep')]==job and r['wb']['status']=='passed',job)
        yield job,r

def errors(root,out):
    info=[]
    for job,r in read(root,'kpoolerror'):
        c,a,b,rep=job
        z=r['catalog']['steps']
        data=dict(case=c,build=b)
        for tag in ('before','errors','active','after'):
            counters=z['pool_'+tag]
            check_storage(counters,b,(job,tag),tag=='active')
            for name,v in zip(('contexts','bytes','active_blocks'),counters):data[tag+'_'+name]=v
        p=z['againpool']['Plan']
        require(p['Actual Rows']==p['Actual Loops']==1,job)
        require(route(p)==route(r['plans']['hot']['Plan']),job)
        data['path']=route(p)
        info.append(data)
    require(len(info)==16,'error/portal coverage')
    save(out,'kpoolerror.csv',info)

def check_client(x,b,job):
    n=x['n']
    require(n==120 and x['libpq']>=190000,job)
    require(x['source']==digest(Path(__file__).with_name('wire.c').read_bytes()+Path(__file__).with_name('perf.c').read_bytes()),job)
    require(x['memory0']==[0,0,0],job)
    for tag in ('memory1','memory2','memory3'):
        check_storage(x[tag],b,(job,tag))
        if pool(b):require(x[tag][0] in (1,2),job)
    require(x['memory3']==x['memory2'],job)
    require(x['before']==[[8,5],[8,5]],(job,x['before']))
    require(x['after']==[[8+64*n,5]]*2,(job,x['after']))
    require(len(x['plans'])==2,job)
    p,q=[v[0]['Plan'] for v in x['plans']]
    require('Route' not in p and route(p)=='U',job)
    require(('Route' in q)==(b in ('kcache','kplus','kplusassert','kfixed','klinear')),(job,q.get('Decision')))
    require(all(v['Actual Rows']==v['Actual Loops']==1 for v in (p,q)),job)
    expected=[[(m+w+j)%4,pct,arm] for w,pct in enumerate(SHARES) for j,arm in enumerate((0,1,1,0,1,0,0,1)) for m in range(4)]
    require([r[:3] for r in x['batches']]==expected and all(len(r)==4 and math.isfinite(r[3]) and r[3]>0 for r in x['batches']),job)
    return route(q),q.get('Decision','unwrapped')

def rollup(obs,draws=1500):
    names=sorted({k[0] for k in obs})
    rng=random.Random(384031)
    results=[]
    for mode in MODES:
        for pct in SHARES:
            def data(c,b):
                return [obs[c,b,mode,pct,q] for q in range(4)]
            for ref,b in [('native','native'),('native','kpool'),('native','kcache'),('native','kplus'),('kpool','kplus'),('kcache','kplus'),('kpool','kpool')]:
                # For native and kpool, on and off are A/A. kplus off uses the pool.
                # Across binaries match round number, not process identity.
                by_case=[[(v[0],v[1],v[1]-v[0],z[1]) for v,z in zip(data(c,b),data(c,ref))] for c in names]
                medians=[[med(q) for q in zip(*raw)] for raw in by_case]
                off,on,paired,base=map(st.mean,zip(*medians))
                dist=[]
                within=[]
                net=[]
                within_net=[]
                for _ in range(draws):
                    samples=[rng.choices(c,k=4) for c in by_case]
                    f,g,h,j=map(ordered_sum,zip(*([med(q) for q in zip(*x)] for x in samples)))
                    within.append(-100*h/f)
                    dist.append(100*(1-g/j))
                    net.append((j-g)/len(names))
                    within_net.append(-h/len(names))
                for values in (dist,within,net,within_net):values.sort()
                lo,hi=int(draws*.025),int(draws*.975)
                gains=[100*(1-y/w) for x,y,z,w in medians]
                results.append(dict(mode=mode,pct=pct,baseline=ref,build=b,scenarios=len(by_case),
                    baseline_us=base,tested_us=on,net_us=base-on,gain=100*(1-on/base),
                    low=dist[lo],high=dist[hi],off_us=off,paired_net_us=-paired,
                    net_low_us=net[lo],net_high_us=net[hi],paired_net_low_us=within_net[lo],paired_net_high_us=within_net[hi],
                    paired_gain=-100*paired/off,paired_low=within[lo],paired_high=within[hi],
                    worst=names[gains.index(min(gains))],worst_gain=min(gains),wins5=sum(g>=5 for g in gains),
                    losses5=sum(g<=-5 for g in gains)))
    return results

def run(root,out,stage='kperf'):
    info=[]
    obs={}
    plans={}
    for job,r in read(root,stage):
        c,a,b,rep=job
        x=r['catalog']['steps']['perf']
        path,choice=check_client(x,b,job)
        plans[c,b,rep]=path
        info.append(dict(case=c,build=b,round=rep,path=path,choice=choice,warm_contexts=x['memory1'][0],
                warm_bytes=x['memory1'][1],end_contexts=x['memory2'][0],end_bytes=x['memory2'][1],
                active_blocks=x['memory2'][2],retained_bytes=x['memory3'][1]))
        for m,mode in enumerate(MODES):
            for pct in SHARES:
                v=[r for r in x['batches'] if r[:2]==[m,pct]]
                times=tuple(st.mean(row[3] for row in v if row[2]==arm) for arm in (0,1))
                obs[c,b,mode,pct,rep]=times
    save(out,stage+'-plans.csv',info)
    if stage=='kperftest':
        require(len(info)==4,'perf smoke')
        return
    require(len(info)==192 and len(obs)==192*16,'client factorial size')
    for (c,b,rep),p in plans.items():
        require(plans[c,'kcache',rep]==plans[c,'kplus',rep],(c,b,rep,'changed path'))
    items=[]
    for c in sorted({i['case'] for i in info}):
        for b in BUILDS:
            for m in MODES:
                for q in SHARES:
                    r=[obs[c,b,m,q,rep] for rep in range(4)]
                    off,on=map(st.median,zip(*r))
                    diff=st.median(v-u for u,v in r)
                    items.append(dict(case=c,build=b,mode=m,pct=q,reference_us=off,tested_us=on,paired_delta_us=diff))
    save(out,'kperf.csv',items)
    rows=rollup(obs)
    save(out,'kperf-summary.csv',rows)
    for r in rows:
        if r['pct'] in (10,100) and r['build']=='kplus':
            print('kperf',r['mode'],r['pct'],r['baseline'],*(round(r[k],2) for k in ('baseline_us','tested_us','gain','low','high','paired_gain')))
if __name__=='__main__':
    root,out=sys.argv[1:3]
    stage=sys.argv[3] if len(sys.argv)>3 else 'kperf'
    if stage=='kpoolerror':errors(root,out)
    else:run(root,out,stage)
