"""Frozen sampling protocol for paired clear-box evaluation, revision 1."""
import random, json, statistics, math, datetime as dt, gzip
from pathlib import Path
INDEX={'u':'acct_u','ver':'acct_ver'}
def random_case(r):
    block=r.choice([8,8,8,32])
    mode=r.choice(['custom','generic'])
    rpc=r.choice([4,4,1.1])
    if r.random()<.54:
        n=r.choice([12000,15000,18437,21319,26667,32453,40000,50001])
        d=r.choice([1,3,7,10,19,50,239,1000,n//2,n])
        p=dict(family='wide',n=n,distinct=d,seed=round(r.random(),8),
            width=r.choice([960,1008,1020,1021,1024,1025,1087,1090,1129]),
            layout=r.choice(['random','random','sorted']),
            stats=r.choice(['default','default','exact','stale']),extra=r.choice([True,False]),
            vacuum=r.random()<.8,mode=mode,rpc=rpc)
    else:
        p=dict(family='versions',n=r.choice([35,36,51,60,78,100,150,500,2000]),
            updates=r.choice([0,31,190,500,1199,2300,3711,4398,5999,8000,9851,11960]),
            horizon=r.choice(['held','held','held','dirty','clean']),
            padding=r.choice([0,0,1800,78000,175000]),bloat=r.choice([0,0,3500,35000,91731]),
            include=r.choice([True,True,False]),mode=mode,rpc=rpc)
    return dict(block=block,params=p)
def spec(i,phase,results):
    r=random.Random((912417 if phase=='blind' else 715203)+i*7907)
    if phase=='blind':return 'blind',random_case(r)
    if i<8:
        b=[8,8,32,32,8,8,32,32][i]
        if i%2==0:
            return 'anchor',dict(block=b,params=dict(family='wide',n=15000,distinct=10,width=1090,seed=.42,mode='generic' if i<4 else 'custom',extra=True,stats='default',vacuum=True,layout='random',rpc=4))
        return 'anchor',dict(block=b,params=dict(family='versions',n=35,updates=8000,mode='custom' if i<4 else 'generic',padding=0,bloat=0,horizon='held',include=True,rpc=4))
    if i%4!=3 or not results:return 'grid',random_case(r)
    # Prefer failures, but vary which version supplies the target.
    cand=sorted(results[-160:],key=lambda z:z['worst'],reverse=True)
    src=r.choice(cand[:min(12,len(cand))])
    p=dict(src['params'])
    field=r.choice((['width','distinct','seed','stats','vacuum','extra','layout'] if p['family']=='wide' else
                    ['updates','horizon','bloat','include','padding','n'])+['rpc','mode','block'])
    b=src['block']
    if field=='block':b=40-b
    elif field in ('vacuum','extra','include'):p[field]=not p[field]
    elif field=='width':p[field]=max(960,min(1130,p[field]+r.choice([-31,-1,1,29])))
    elif field=='distinct':p[field]=max(1,min(p['n'],p[field]+r.choice([1,-1,11,101])))
    elif field=='n':p[field]=r.choice([35,39,99,200,401,700,1999])
    elif field=='seed':p[field]=round(r.random(),8)
    elif field=='updates':p[field]=max(0,min(12000,p[field]+r.choice([-2017,-243,-1,1,403,2401])))
    elif field in ('padding','bloat'):p[field]=r.randint(0,100000)
    else:
        values={'rpc':[1.1,4],'stats':['default','stale','exact'],'mode':['generic','custom'],
                'layout':['random','sorted'],'horizon':['clean','dirty','held']}[field]
        p[field]=r.choice([v for v in values if v!=p[field]])
    return 'neighbor',dict(block=b,params=p,parent=src['id'],varied=field)
def walk(p):
    yield p
    for q in p.get('Plans',[]):yield from walk(q)
def measure(p):
    node=p['Plan']
    indexes=[q['Index Name'] for q in walk(node) if 'Index Name' in q]
    b=sum(node.get(scope+' '+op+' Blocks',0) for scope in ('Local','Shared') for op in ('Hit','Read'))
    if b<1 or node['Actual Rows']!=1: raise ValueError('bad root count')
    return {'path':'+'.join(indexes) or node['Node Type'],'b':b,'cost':node['Total Cost'],
            'planning':p.get('Planning Time'),'ms':p.get('Execution Time')}
def score(record):
    details={}
    for v,z in record['plans'].items():
        m={k:measure(p) for k,p in z.items()}
        for name,x in m.items():
            if '_force_' in name:continue
            checks={k.split('_force_')[1]:value for k,value in m.items() if k.startswith(name+'_force_')}
            valid={i:y for i,y in checks.items() if y['path']==INDEX.get(i,i)}
            options=[x]+list(valid.values())
            best=min(options,key=lambda y:y['b'])
            ok=len(valid)==len(checks) and len({y['path'] for y in options})>=2
            details.setdefault(name,{})[v]=dict(x,best=best['b'],regret=x['b']/best['b'],
                excess=x['b']-best['b'],valid=ok,forced={k:y['b'] for k,y in valid.items()})
    return details
def summary(id,kind,job,record,focus):
    scores=score(record)
    eligible=[row[focus]['regret'] for row in scores.values() if all(y['valid'] for y in row.values())]
    return {**job,'id':id,'kind':kind,'order':record['order'],'focus':focus,'scores':scores,
        'worst':max(eligible,default=0),'created':dt.datetime.now().astimezone().isoformat(timespec='seconds')}
