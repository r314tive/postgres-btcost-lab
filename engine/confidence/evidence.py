"""Independent checks for Workbench records before using any latency."""
import hashlib, json, statistics, math, sys
from pathlib import Path
from collections import defaultdict
import measured as timing

def require(test, why):
    if not test: raise ValueError(why)
def digest(b):
    return hashlib.sha256(b).hexdigest()
def route(p):
    if 'Route' in p:
        require(p['Custom Plan Provider']=='LabBatch' and p['Native route']=='U','unexpected wrapper')
        used=[c for c in p['Plans'] if c['Actual Loops']>0]
        require(len(used)==1 and route(used[0])==p['Route'],'wrong active child')
        return p['Route']
    require(p['Node Type']=='Index Scan',p['Node Type'])
    return {'acct_u':'U','acct_ver':'V'}[p['Index Name']]
def cost(p):
    return sum(p[x+' '+y+' Blocks'] for x in ('Shared','Local') for y in ('Hit','Read'))
def life(x):
    require(x['n']==48 and tuple(b['key'] for b in x['batches'])==timing.ORDER,'wrong lifecycle')
    require(all(math.isfinite(b['us']) and b['us']>0 for b in x['batches']),'bad lifecycle times')
    return {k:statistics.mean(b['us'] for b in x['batches'] if b['key']==k) for k in (7,8)}
def read(root,name,*,partial=False,stable=True):
    root=Path(root)
    p=root/'results'/name
    data=(p/'schedule.json').read_bytes()
    if not partial:require((p/'complete').read_text().strip()==digest(data),name+' incomplete')
    spec=json.loads(data)
    q=spec['queue']
    require(name==spec['stage'] and len(q)==len(spec['builds'])*len(spec['sql'])*spec['reps'],'bad schedule')
    require(len(set(spec['binaries'].values()))==len(spec['builds']),'repeated binary')
    require(len(set(map(tuple,q)))==len(q),'duplicate job')
    if not partial: require(len(list(p.glob('[0-9][0-9][0-9][0-9].json')))==len(q),'missing/extra record')
    for f,h in spec['sql'].items():
        paths=[root/'sql'/name/f,root.parent/'jobs'/name/f]
        source=next((x for x in paths if x.is_file()),None)
        require(source is not None and digest(source.read_bytes())==h,f)
    out={}
    common=set()
    for i,job in enumerate(q):
        f=p/f'{i:04d}.json'
        if partial and not f.exists():break
        row=json.loads(f.read_bytes())
        case,arm,build,rep=job
        require([row[k] for k in ('case','arm','build','rep')]==job and row['stage']==name and row['index']==i,job)
        require(0<=rep<spec['reps'] and row['binary_sha']==spec['binaries'][build] and row['source_sha']==spec['sql'][case+'-'+arm+'.sql'],job)
        require(row['wb']['status']=='passed' and row['wb']['exit_code']==0 and row['wb']['workload_spec']=='sql/bt', job)
        common.add(tuple(row[k] for k in ('config_sha','cli_sha','postgres','workbench')))
        require(row['result']=={'pins':0,'keys':[[1,'7',7,'x'],[1,'8',8,'x']]},job)
        cat=row['catalog']
        require(cat['block']==8192 and cat['pin']==1 and not cat['generations'], job)
        steps=cat['steps']
        bench=steps['bench']
        times=timing.means(bench)
        cycle=life(steps['life']) if 'life' in steps else {}
        for k,lab in ((7,'hot'),(8,'cold')):
            plan=row['plans'][lab]['Plan']
            require(plan['Actual Loops']==1 and plan['Actual Rows']==1, job)
            path=route(plan)
            if build=='native':require('Route' not in plan,job)
            if 'Route' in plan:
                require(plan['Plans'][0]['Index Name']=='acct_u',job)
                if build=='kstock':require(path=='U' and plan['First TIDs']==-1,job)
            if stable:
                for batch in bench['batches']:
                    if batch['key']!=k:continue
                    require((batch['v_tids']>0)==(path=='V') and (batch['u_tids']>0)==(path=='U'),(job,k,batch))
                    require(batch['u_scans']+batch['v_scans']>=bench['n'],job)
            x=(case,rep,k)
            item=out.setdefault(x,{})
            require(build not in item,x)
            item[build]=dict(us=times[k],once=cycle.get(k),plan=plan,path=path,b=cost(plan),
                source=row['source_sha'],script=row['script_sha'],result=row['result'],bench=bench)
    require(len(common)==1,'mixed versions')
    for x,group in out.items():
        if partial and len(group)<len(spec['builds']):continue
        require(set(group)==set(spec['builds']),x)
        require(len({o['script'] for o in group.values()})==1,x)
        if 'native' in group:
            baseline=group['native']['plan']
            for b,o in group.items():
                p=o['plan']
                if 'Route' not in p:
                    require(o['path']==group['native']['path'],(x,b,'stock mismatch'))
                    continue
                require(group['native']['path']=='U',(x,b,'wrong native'))
                child=p['Plans'][0]
                for field in ('Index Name','Index Cond','Filter','Scan Direction','Plan Rows','Total Cost','Startup Cost'):
                    require(child.get(field)==baseline.get(field),(x,b,field,child.get(field),baseline.get(field)))
    return spec,out
