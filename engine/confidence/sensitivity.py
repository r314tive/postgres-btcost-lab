"""Training stability and discrete allocation bounds for observed workloads."""
from pathlib import Path
import math,csv,itertools,json,sys,statistics as st
from evidence import read,require
import fit

def training(root,out,model):
    spec,obs=read(root,'ktrain')
    records=[]
    for group in model['groups']:
        w=group['items']
        def win(x,i):
            q=obs[x['case'],i,7]
            return q['kpilot']['us']<.95*q['native']['us']
        a,b=[sum(win(x,i) for x in w) for i in [0,1]]
        records.append(dict(row=group['row'],col=group['col'],confirmed=group['wins'],
            wins0=a,wins1=b,discordant=sum(win(x,0)!=win(x,1) for x in w),
            score0=fit.lower(a,len(w)),score1=fit.lower(b,len(w)),
            score=group['bp'],mean_saved_us=st.mean(x['native']-x['pilot'] for x in w)))
    (out/'training-stability.json').write_bytes((json.dumps(records,indent=1)+'\n').encode())
    return records

def allocations(lookup,scenarios,weights):
    # Fixed traffic per scenario. The *local* hot fraction may depend on the
    # data history. For each attainable total evaluate all finite assignments.
    result={}
    pairs=[[lookup[c,w] for w in weights] for c in scenarios]
    for indices in itertools.product(range(len(weights)),repeat=len(scenarios)):
        p=tuple(weights[j] for j in indices)
        total=sum(p)
        ref=test=0
        for arr,j in zip(pairs,indices):
            x,y=arr[j]
            ref+=x
            test+=y
        gain=100*(1-test/ref)
        item=result.setdefault(total,dict(n=0,best=-math.inf,worst=math.inf,equal=None))
        item['n']+=1
        for label,check in [('best',gain>item['best']),('worst',gain<item['worst'])]:
            if check:
                item[label]=gain
                item[label+'_pct']=list(p)
                item[label+'_net_us']=(ref-test)/len(scenarios)
        if min(p)==max(p):item['equal']=gain
    return result

def grid(out,stage):
    with (out/('stream.csv' if stage=='kstream' else stage+'.csv')).open() as f:raw=list(csv.DictReader(f))
    histories=sorted({x['case'] for x in raw})
    weights=sorted({int(x['pct']) for x in raw})
    require(len(histories)==6 and weights==[0,5,10,25,50,100],stage)
    builds=sorted({x['build'] for x in raw}-{'native'})
    lookup={(x['case'],int(x['pct']),x['build']):float(x['us']) for x in raw}
    all_data={}
    for b in builds:
        v=allocations({(c,w):(lookup[c,w,'native'],lookup[c,w,b]) for c in histories for w in weights},histories,weights)
        require(sum(x['n'] for x in v.values())==46656 and all(v[6*w]['equal'] is not None for w in weights),'bad allocation')
        all_data[b]=v
    data=dict(order=histories,shares=weights,by_total_percentage_points=all_data)
    (out/(stage+'-mix.json')).write_bytes((json.dumps(data,sort_keys=True,indent=1)+'\n').encode())
    return data
if __name__=='__main__':
    d=Path(sys.argv[1])
    for name in sys.argv[2:]:
        data=grid(d,name)['by_total_percentage_points']
        for k,r in data.items():
            for p in (5,10,25,50):print(name,k,p,[round(r[6*p][z],2) for z in ('worst','equal','best')])
