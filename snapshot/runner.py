"""Windows coordinator. Never adopts another instance or external database."""
import sys,os,time,pathlib,subprocess as sp,msvcrt,json,datetime as dt,random,gzip,traceback,hashlib,shutil
import host,control,protocol
from host import R,A,STOP_NEW,DEADLINE
os.chdir(R)
def now():return dt.datetime.now().astimezone().isoformat(timespec='seconds')
def event(what,**kw):
    d=dict(time=now(),event=what,**kw)
    (A/'progress.tmp').write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
    (A/'progress.tmp').replace(A/'progress.json')
    with (A/'events.jsonl').open('a',encoding='utf8') as f:print(json.dumps(d,ensure_ascii=False),file=f)
    print(d,flush=True)
def git(*args):
    return sp.run(['git',*args],cwd=R,capture_output=True,timeout=40,creationflags=sp.CREATE_NO_WINDOW)
def commit(label):
    files=['records','summaries','results.md','decisions.csv']
    files=[f for f in files if (R/f).exists()]
    if not files:return
    g=git('add','--',*files)
    if g.returncode:raise RuntimeError('git add: '+g.stderr.decode(errors='replace')[-600:])
    if git('diff','--cached','--quiet','--',*files).returncode:
        g=git('commit','--only','-m',label,'--',*files)
        if g.returncode:raise RuntimeError('git commit: '+g.stderr.decode(errors='replace')[-600:])
def store(path,body):
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(body);tmp.replace(path)
def ready():
    s=host.getstatus()
    if 'b8/ready' not in s or 'b32/ready' not in s:raise RuntimeError(s)
def refresh(final=False):
    if (R/'report.py').is_file():
        try:
            sp.run([sys.executable,'-B','report.py']+(['--finish'] if final else []),check=True,timeout=130,creationflags=sp.CREATE_NO_WINDOW)
        except Exception:
            event('report_error',details=traceback.format_exc()[-1600:])
            if final:raise
    commit(('Finish' if final else 'Checkpoint')+' paired B-tree experiments '+now())
def main():
    lock=(A/'runner.lock').open('a+b');lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:print('Already running');return
    if time.time()>STOP_NEW or (A/'halt').exists():return
    (A/'runner.pid').write_text(str(os.getpid()))
    for d in ['summaries','records']:(R/d).mkdir(exist_ok=True)
    allrows=[json.loads(f.read_text()) for f in sorted((R/'summaries').glob('*.json'))]
    rows=[z for z in allrows if z['kind']!='blind']
    blinded=[z for z in allrows if z['kind']=='blind']
    idx=max([int(z['id'][1:]) for z in allrows]+[-1])+1
    fails=0
    sig=None
    last_commit=0
    try:
        event('starting',next=idx)
        while time.time()<STOP_NEW and not (A/'stop').exists() and not (A/'halt').exists():
            if (A/'pause').exists():
                time.sleep(8);continue
            try:
                blind=time.time()>=dt.datetime.fromisoformat('2026-12-28T16:30:00+05:00').timestamp()
                conf=json.loads((R/'policy.json').read_text())
                protected=['guest.py','versions_sweep.py','wide_sweep.py','protocol.py','runner.py','compile.sh']
                def sha(name):return hashlib.sha256((R/name).read_bytes()).hexdigest()
                if blind:
                    freeze=R/'frozen.json'
                    if not freeze.exists():
                        conf['hashes']={v:sha(v+'.patch') for v in conf['versions'] if v!='base'}
                        conf['protocol']={k:sha(k) for k in protected}
                        store(freeze,json.dumps(conf,sort_keys=True,indent=2).encode())
                        git('add','--','frozen.json');git('commit','--only','-m','Freeze before independent draws','--','frozen.json')
                    conf=json.loads(freeze.read_text())
                    for v,h in conf['hashes'].items():
                        if sha(v+'.patch')!=h:raise RuntimeError('frozen implementation changed')
                    if any(sha(k)!=h for k,h in conf['protocol'].items()):raise RuntimeError('frozen protocol changed')
                mask=conf['versions']
                assert len(set(mask))==len(mask) and {'base','tail',conf['target']}<=set(mask)
                files=[R/n for n in ('guest.py','versions_sweep.py','wide_sweep.py')]+[R/(v+'.patch') for v in mask if v!='base']
                token=[(str(f),f.stat().st_mtime_ns) for f in files]+[(A/'vm.pid').read_text()]
                if token!=sig:
                    ready();control.deploy();sig=token
                phase='blind' if blind else 'explore'
                pending=[] if blind else [n for n in conf.get('retest',[]) if not any(
                    r['kind']=='retest' and r['parent']==n and r['focus']==conf['target']
                    and set(r['order'])==set(mask) for r in rows)]
                if pending:
                    prior=next(r for r in rows if r['id']==pending[0])
                    kind='retest'
                    job=dict(block=prior['block'],params=prior['params'],parent=prior['id'])
                else:
                    kind,job=protocol.spec(len(blinded) if blind else idx,phase,rows)
                versions=list(mask)
                random.Random(78487+idx).shuffle(versions)
                uid='t%06d'%idx
                if shutil.disk_usage(A).free<5*2**30 or shutil.disk_usage(R).free<4*2**30:raise RuntimeError('low spare disk space')
                event('running',id=uid,kind=kind,job=job,versions=versions)
                raw=control.request({**job,'versions':versions})
                rec=json.loads(gzip.decompress(raw))
                assert rec['params']==job['params'] and rec['order']==versions
                wanted={v:sha(v+'.patch') if v!='base' else '9a96fa1fb5bb' for v in versions}
                if rec['patches']!=wanted:raise RuntimeError('binary signature mismatch')
                info=protocol.summary(uid,kind,job,rec,conf['target'])
                info['patches']=wanted
                store(R/'records'/(uid+'.json.gz'),raw)
                store(R/'summaries'/(uid+'.json'),json.dumps(info,sort_keys=True,separators=(',',':')).encode())
                (blinded if blind else rows).append(info)
                event('saved',id=uid,total=len(rows)+len(blinded),worst=info['worst'])
                idx+=1;fails=0
                if time.time()-last_commit>=180 or (R/'report.py').exists() and not (R/'results.md').exists():
                    refresh();last_commit=time.time()
                time.sleep(max(2, min(120, int(conf.get('min_pause',6)))))
            except Exception:
                fails+=1;sig=None
                event('failure',id=idx,attempt=fails,details=traceback.format_exc()[-2000:])
                if fails==3 and time.time()<STOP_NEW:
                    (A/'attention.txt').write_text('Inspect events.jsonl. Failed at trial '+str(idx))
                if fails>=4:break
                time.sleep(20*fails)
        final=time.time()>=STOP_NEW or (A/'finish').exists()
        refresh(final)
        if final:(A/'halt').touch()
        event('finished' if final else 'stopped',total=len(rows)+len(blinded),fails=fails)
    finally:
        (A/'runner.pid').unlink(missing_ok=True)
if __name__=='__main__':main()
