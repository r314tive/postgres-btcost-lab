"""Recreate all SQL in isolation from the generators, then compare the receipts."""
from pathlib import Path
import tempfile,sys,subprocess,shutil,tarfile
from evidence import require

DEPS="""engine/budget/different.py engine/budget/workloads.py engine/cross.py engine/design.py
engine/dispatch/holdout.py engine/dispatch/stats_cases.py engine/dispatch/timing.py engine/frozen/holdout.json
engine/horizon.py engine/seen_design.py engine/signal/aliasing.py engine/signal/compact.py engine/signal/fixtures.py
engine/signal/generate.py engine/signal/guard.py engine/signal/proxy.py engine/signal/regress.py engine/signal/reinsert.py
engine/trial.py matrix.py mix.py snapshot/SHA256SUMS snapshot/records/t002643.json.gz snapshot/records/t002808.json.gz
snapshot/records/t002827.json.gz snapshot/records/t002844.json.gz snapshot/records/t002854.json.gz snapshot/versions_sweep.py""".split()
def generate(tmp):
    source=Path(__file__).resolve().parent
    clone=tmp/'engine/confidence'
    jobs=tmp/'jobs'
    jobs.mkdir()
    clone.mkdir(parents=True)
    for name in DEPS:
        (tmp/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source.parents[1]/name,tmp/name)
    for pattern in ('*.py','*.sql'):
        for p in source.glob(pattern):
            shutil.copyfile(p,clone/p.name)
    def run(file,folder=''):
        subprocess.run([sys.executable,'-X','utf8','-B',file+'.py',str(jobs/folder)],cwd=clone,check=True)
    def duplicate(stage,origin):
        shutil.copytree(jobs/origin,jobs/stage)
    run('../dispatch/stats_cases','ncheck')
    duplicate('ksmoke','ncheck')
    run('cases','ktrain')
    run('validation_cases')
    duplicate('ksweep','kvalid')
    duplicate('kcounter','kvalid')
    run('old','kold')
    run('audit','kaudit')
    run('follow')
    duplicate('kverify','kchange')
    run('challenge')
    run('pair')
    run('transactions','ktx')
    run('stream','kstream')
    run('cross','kcross')
    target=jobs/'kassertions'
    target.mkdir()
    for stage in ('kaudit','kpair','kverify'):
        for p in (jobs/stage).glob('*.sql'):
            shutil.copyfile(p,target/(stage+p.name))
    for tool in ('outcomes','spread','wire','phases','limitcases','frontier','maps','allocator','observer'):
        run(tool)
    for f in clone.glob('*.json'):
        require(f.read_bytes()==(source/f.name).read_bytes(),f.name)
    return jobs

def verify(src,jobs):
    actual={p.relative_to(jobs).as_posix():p.read_bytes() for p in jobs.glob('*/*.sql')}
    expected={}
    if src.is_dir():
        expected={p.relative_to(src).as_posix():p.read_bytes() for p in src.glob('*/*.sql') if (jobs/p.parent.name).exists()}
        for stage in ('ncheck','ksmoke'):
            for f in (src/'statstime').glob('*.sql'):expected[stage+'/'+f.name]=f.read_bytes()
    else:
        with tarfile.open(src,mode='r:gz') as f:
            for item in f:
                if item.name.startswith('sql/'):
                    key=item.name[4:]
                    require(key not in expected,key)
                    expected[key]=f.extractfile(item).read()
    mismatch=[k for k in sorted(actual.keys() | expected.keys()) if actual.get(k)!=expected.get(k)]
    require(not mismatch,(len(mismatch),mismatch[:10]))
    print(len(actual),'regenerated SQL files,',len(set(actual.values())),'distinct bodies,',len({k.split("/")[0] for k in actual}),'stages')
if __name__=='__main__':
    source=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().with_name('runs.tar.gz')
    with tempfile.TemporaryDirectory() as d:
        verify(source,generate(Path(d)))
