"""Independent receipts audit. Does not require installed PostgreSQL."""
from pathlib import Path
import json,csv,hashlib,random,importlib.util
from evidence import require,digest
import meters
def inspect(root,out):
    base=Path(__file__).resolve().parents[1]
    paths={'trial.py':base/'trial.py','driver.py':base/'budget/driver.py','run_signal.py':base/'signal/run_signal.py'}
    code={n:digest(p.read_bytes()) for n,p in paths.items()}
    spec=importlib.util.spec_from_file_location('workbench_trial',paths['trial.py'])
    trial=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    conf=digest((trial.CONF+"unix_socket_directories='.'\n").encode())
    project=digest((base.parent/'snapshot/project.patch').read_bytes())
    timers={}
    groups={}
    builds={}
    sig=set()
    stage_table=[]
    scripts={}
    budget=[]
    for folder in sorted((root/'results').iterdir()):
        stage=folder.name
        schedule=json.loads((folder/'schedule.json').read_bytes())
        q=schedule['queue']
        require(code==schedule['code'] and project==schedule['patches']['project'],'runner or project changed')
        if (root/'sql'/stage).exists():
            expected={k:digest(trial.wrap((root/'sql'/stage/k).read_text(encoding="utf-8")).encode()) for k in schedule['sql']}
        else:expected=None
        rng=random.Random(schedule['seed'])
        files=sorted(schedule['sql'])
        rng.shuffle(files)
        jobs=[]
        for filename in files:
            variants=list(schedule['builds'])
            rng.shuffle(variants)
            jobs.extend([*filename[:-4].split('-',1),b] for b in variants)
        require(jobs==[j[:3] for j in q if j[3]==0],stage+' seeded order')
        require(len(q)==len(set(tuple(t) for t in q)),stage)
        require(len(q)==len(schedule['builds'])*schedule['reps']*len(schedule['sql']),stage)
        require(len(q)==len(list(folder.glob('[0-9][0-9][0-9][0-9].json'))),stage)
        for rep in range(schedule['reps']):
            r=[task[:3] for task in q if task[3]==rep]
            original=[task[:3] for task in q if task[3]==0]
            require(r==(original[::-1] if rep%2 else original),stage+' order')
        hot=0
        duration=0
        measured=0
        wall=0
        first=None
        last=None
        for i,(case,arm,b,rep) in enumerate(q):
            row=json.loads((folder/f'{i:04d}.json').read_bytes())
            source=case+'-'+arm+'.sql'
            require(row['source_sha']==schedule['sql'][source] and row['binary_sha']==schedule['binaries'][b],stage)
            require(scripts.setdefault((stage,source),row['script_sha'])==row['script_sha'],'script differs')
            require(row['wb']['requires_postgres'] and row['wb']['workload_kind']=='sql' and row['result']['pins']==0,stage)
            if expected:require(row['script_sha']==expected[source],stage+' wrapped SQL')
            require(row['config_sha']==conf,stage+' PostgreSQL configuration')
            sig.add((row['postgres'],row['workbench'],row['config_sha'],row['cli_sha']))
            require(row['catalog']['block']==8192 and row['catalog']['pin']==1,'catalog')
            require(not row['catalog']['generations'],'unexpected LABGEN')
            require(row['result']['keys'][1]==[1,'8',8,'x'] and row['result']['keys'][0][1]=='7',stage)
            for tag,index in [('hot_force_u','acct_u'),('cold_force_u','acct_u'),('hot_force_ver','acct_ver'),('cold_force_ver','acct_ver')]:
                def indexes(p):
                    v=[p['Index Name']] if 'Index Name' in p else []
                    return v+[n for child in p.get('Plans',[]) for n in indexes(child)]
                require(indexes(row['plans'][tag]['Plan'])==[index],(stage,source,tag))
            for label,p in row['plans'].items():
                require(p['Plan']['Actual Loops']==1 and p['Plan']['Actual Rows']==1,(stage,source,label))
            require(set(row['plans'])=={'hot','cold','hot_force_u','hot_force_ver','cold_force_u','cold_force_ver'},'plan labels')
            require(builds.setdefault(b,row['binary_sha'])==row['binary_sha'],b)
            meters.add(timers,stage,row['catalog']['steps'])
            duration+=row['wb']['duration_ms']
            wall+=row['wall_s']
            if first is None:first=row['wb']['started_at']
            last=row['wb']['finished_at']
            if 'bench' in row['catalog']['steps']:
                hot+=1
                t=row['catalog']['steps']['bench']
                measured+=sum(y['us']*t['n'] for y in t['batches'])
        budget.append([stage,first,last,duration,round(measured/1e6,6),round(wall,4)])
        groups[stage]=schedule
        stage_table.append([stage,len(schedule['sql']),len(schedule['builds']),schedule['reps'],len(q),hot])
    require(len(sig)==1,'mixed hosts/builds')
    require(len(set(builds.values()))==len(builds),'aliased build')
    for s,t in [('kvalid','kcounter'),('kvalid','ksweep'),('kchange','kverify'),('kstream','kmixed'),('kassertions','kchecks'),('kchecks','kfastassert'),('ksparse','kcapreplay'),('klimitchecks','klimitassert'),('kwirelimit','kprotocolcheck'),('klimitchecks','kpoolcheck'),('kpoolcheck','kplusassert'),('kdiff','kmechanism')]:
        if t in groups:require(groups[s]['sql']==groups[t]['sql'],t+' changed workloads')
    if 'kpair' in groups:
        require(groups['kpair']['sql']['multiple-pinned-live.sql']==groups['kproofset']['sql']['p64-pinned-live.sql'],'pair changed')
    if 'kassertions' in groups:
        require(groups['kassertions']['patches']['kassert']==groups['kpair']['patches']['kproof'],'assert patch mismatch')
    if 'kfastassert' in groups:
        require(groups['kfastassert']['patches']['kautoassert']==groups['kchecks']['patches']['kauto'],'auto assert mismatch')
    if 'klimitassert' in groups:
        require(groups['klimitassert']['patches']['kcacheassert']==groups['klimitchecks']['patches']['kcache'],'limit assert mismatch')
    if 'kplusassert' in groups:
        require(groups['kplusassert']['patches']['kplusassert']==groups['kpoolcheck']['patches']['kplus'],'plus assert mismatch')
    if 'kperf' in groups:
        require(len(groups['kperf']['sql'])==12,'performance grid')
        require(groups['kperftest']['sql'].items()<=groups['kperf']['sql'].items(),'client smoke mismatch')
    if 'kheld' in groups:
        tested=set(groups['kheld']['sql'].values())
        require(len(tested)==24,'new tests')
        for earlier in ('ktrain','kvalid','kfollow','kproofset','kcounter','kstress','kpair'):
            require(tested.isdisjoint(groups[earlier]['sql'].values()),'unchanged SQL reused for kheld')
    if 'kfrontier' in groups:
        held=set(groups['kfrontier']['sql'].values())
        require(len(held)==24,'new tests')
        for earlier in ('ktrain','kvalid','kfollow','kproofset','kcounter','kstress','kpair','kheld','ksparse','klimit'):
            require(held.isdisjoint(groups[earlier]['sql'].values()),'unchanged SQL reused for kfrontier')
    out.mkdir(exist_ok=True,parents=True)
    meters.write(out,timers)
    with (out/'runs.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['stage','sql','builds','rounds','clusters','clusters_with_warm_timer'])
        w.writerows(stage_table)
    with (out/'experiment_time.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['stage','first_workload','last_workload','workbench_workloads_ms','bench_blocks_seconds','sum_cluster_wall_s'])
        w.writerows(budget)
    (out/'binaries.json').write_bytes((json.dumps(builds,indent=1,sort_keys=True)+'\n').encode())
    return sum(x[4] for x in stage_table)
