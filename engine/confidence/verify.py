"""Check archived queries and compute results without running a database."""
from pathlib import Path
import sys,tarfile,tempfile,json,os
import evidence as ev
import weights,layout,opportunity,bounds,horizon,allocperf,audit_runs,value,witness,wire,phases,sensitivity,safety,maps,linear,recipe
import fit,analyze,changes,repeats,legacy,costs,transactions,cross,stream
from evidence import require
def verify(root,out):
    expected={}
    allrows=0
    for p in (root/'results').iterdir():
        raw=(p/'schedule.json').read_bytes()
        s=json.loads(raw)
        require(ev.digest(raw)==(p/'complete').read_text().strip(),p.name)
        for f,h in s['sql'].items():
            require(ev.digest((root/'sql'/p.name/f).read_bytes())==h,f)
        for b,h in s['patches'].items():
            if b=='project':continue
            require(ev.digest((Path('patches')/(b+'.patch')).read_bytes())==h,b)
        for b,h in s['binaries'].items():
            require(expected.setdefault(b,h)==h,(p.name,b,'binary changed'))
        for i,job in enumerate(s['queue']):
            d=json.loads((p/f'{i:04d}.json').read_bytes())
            c,a,b,rep=job
            require([d[k] for k in ('case','arm','build','rep')]==job and d['index']==i and d['stage']==p.name,job)
            require(d['wb']['status']=='passed' and d['wb']['exit_code']==0 and d['wb']['workload_spec']=='sql/bt',job)
            require(d['binary_sha']==s['binaries'][b] and d['source_sha']==s['sql'][c+'-'+a+'.sql'],job)
            require(d['postgres']=='9a96fa1fb5bb237355a81ae9580365c4193bb0fe' and d['workbench']=='165b9eded991c9604c072c9f0d8580ec822b023e',job)
            allrows+=1
    require(audit_runs.inspect(root,out)==allrows,'audit count')
    print('Hash-checked records',allrows)
    layout.verify()
    recipe.check(root,(root/'results/khorizon').exists())
    safety.check(root,out)
    if (root/'results/kleaves').exists():maps.analyze(root,out)
    if (root/'results/kpristine').exists():maps.analyze(root,out,'kpristine')
    if (root/'results/kheap').exists():
        import observer
        observer.audit(root,out)
    model=fit.fit(root)
    require(fit.header(model)==Path('model.h').read_text(),'wrong fitted model')
    require(model==json.loads(Path('model.json').read_bytes()),'wrong evidence')
    calibrated=linear.train(model)
    require(linear.header(calibrated)==Path('linear.h').read_text(),'linear constants')
    frozen=json.loads(Path('linear.json').read_bytes())
    for k in ('coefficient_ps','train','calibration','rank'):require(frozen[k]==calibrated[k],k)
    for k in ('intercept','alpha','beta','correction'):require(abs(frozen[k]-calibrated[k])<1e-8,k)
    sensitivity.training(root,out,model)
    stages=[name for name in ['kvalid','kstress','kfollow','kcounter','kproofset','kpair','ksweep','kheld','ksparse','klimit','kcapreplay','kfrontier'] if (root/'results'/name).exists()]
    records=[r for stage in stages for r in analyze.finalstage(root,stage,model)]
    if not records:return
    analyze.export(records,out)
    if "kfrontier" in stages:opportunity.inspect(records,out,model)
    costs.save(records,out)
    value.write(out)
    if (root/"results/kpair").exists():witness.witness(root,out)
    for stage in ('kold','kaudit','kpages'):
        if (root/'results'/stage).exists():legacy.export(root,stage,out)
    if (root/'results/kchange').exists():
        data=changes.check(root)
        if (root/'results/kverify').exists():data+=changes.check(root,'kverify')
        (out/'transitions.json').write_bytes((json.dumps(data,indent=1)+'\n').encode())
    for s in ('kstream','kmixed','kmany'):
        if (root/'results'/s).exists():
            stream.run(root,out,s)
            if s!='kmany':sensitivity.grid(out,s)
    for s in ('kwarm','kwire','kwirelimit','kprotocolcheck','kwireedge'):
        if (root/'results'/s).exists():wire.analyze(root,out,s)
    for name in ('kphase','kdiff','kmechanism'):
        if (root/'results'/name).exists():phases.analyze(root,out,name)
    if (root/'results/kwireedge').exists():
        import transfer
        for p in (root/'sql/kwireedge').glob('*.sql'):
            a,b=p.read_bytes().split(Path('wire.sql').read_bytes())
            source=(root/'sql/kfrontier'/p.name).read_bytes()
            require(source.startswith(a) and source.endswith(b) and source[:-len(b)].endswith(Path('lifecycle.sql').read_bytes()),p.name)
        transfer.run(out)
    if (root/'results/kpoolerror').exists():allocperf.errors(root,out)
    for name in ('kperftest','kperf'):
        if (root/'results'/name).exists():allocperf.run(root,out,name)
    if (root/'results/khorizon').exists():horizon.run(root,out)
    if (root/'results/kperf').exists():
        import paths_cost
        paths_cost.table(out)
    for name in ('kwire','kwirelimit','kwireedge','kperf'):
        if (root/'results'/name).exists():
            bounds.run(out,name)
            weights.run(out,name)
    if (root/'results/kperf').exists():
        import contrasts
        contrasts.run(root,out)
    if (root/'results/kcross').exists():cross.compare(root,out)
    if (root/'results/ktx').exists():transactions.analyze(root,out)
    if (root/'results/kfrontier').exists():
        import overlap
        overlap.run(root,out)
    if Path('training-fit.json').exists():
        import training_fee
        training_fee.charge(root,out)
        if (root/"results/kperf").exists():
            import deployment
            deployment.run(out)
    for name in ('kfollow','kcounter','kproofset','kpair','kheld','ksparse','klimit','kcapreplay','kfrontier'):
        if name in stages:repeats.run(root,out,name)
if __name__=='__main__':
    os.chdir(Path(__file__).resolve().parent)
    dest=Path(sys.argv[1] if len(sys.argv)>1 else 'checked')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        with tarfile.open('runs.tar.gz','r:gz') as archive:
            for item in archive:
                import re
                require(item.isfile() and re.fullmatch(r'(?:sql|results)/[a-z0-9]+/[a-zA-Z0-9_.-]+',item.name) and not '..' in item.name, item.name)
                p=root/item.name
                p.parent.mkdir(exist_ok=True,parents=True)
                require(not p.exists(),item.name)
                p.write_bytes(archive.extractfile(item).read())
        verify(root,dest)
