"""The SQL and run order for the comparison with the same batch allocator."""
from pathlib import Path
import hashlib
import json
import tarfile
import sys
import csv

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'confidence'
sys.path.insert(0,str(OLD))
import cases, old, outcomes, spread
# Earlier generators prepend several directories, including their own verify.py.
sys.path.insert(0, str(HERE))

BUILDS = ['native', 'kpool', 'kfixed', 'kplus', 'klinear']
SHORT = ('s11','s22','s34','s43','s52','s64','neighbor','common','drift','sparse')
STAGES = {
    # Two new builds on the 24 previous enabled-path controls, no performance claim.
    'rcheck': (181201, 1, ['kfixed','klinear']),
    'rfirst': (181207, 2, BUILDS),
    'rsecond': (181211, 2, BUILDS),
    'rthird': (181217, 2, BUILDS),
    'rlifea': (181219, 2, BUILDS),
    'rlifeb': (181223, 2, BUILDS),
}

def grid():
    g={}
    for i,n in enumerate([433,521,606,702,837,997],1):
        for j,c in enumerate([2,14,61,108],1):
            # Two table sizes and two statistics ages in each row.
            fresh='fresh' if (i+j//2)%2==0 else 'stale'
            g[f's{i}{j}']=(n,c,fresh,1,7,8000 if (i+j)%2==0 else 24000)
    g.update(neighbor=(1096,2,'stale',1,6,8000),
             cheap=(136,4,'fresh',1,7,8000),
             common=(1121,483,'fresh',1,7,24000),
             hidden=(1121,483,'stale',1,7,24000),
             drift=(1121,514,'drift',53,7,8000),
             sparse=(24000,3017,False,1116))
    return g

def queries():
    with tarfile.open(OLD/'runs.tar.gz') as t:
        checks={Path(p.name).name:t.extractfile(p).read() for p in t
                if p.isfile() and p.name.startswith('sql/klimitchecks/')}
    assert len(checks)==24
    wire=(OLD/'wire.sql').read_text()
    original=cases.timing.BLOCK+(OLD/'lifecycle.sql').read_text()
    def sql(arg,client):
        body=spread.generate(*arg) if len(arg)==4 else outcomes.make(arg)
        replacement=wire.replace('lab/conf/wire"',f'lab/conf/{client}"').replace('STEP wire',f'STEP {client}')
        return cases.w.once(body.decode(),original,replacement).encode()
    full={k+'-pinned-live.sql':sql(v,'perf') for k,v in grid().items()}
    short={k+'-pinned-live.sql':sql(grid()[k],'horizon') for k in SHORT}
    with (OLD/'tables/input-overlap.csv').open() as f:
        previous={r['prefix_sha256'] for r in csv.DictReader(f)}
    marker=b'\\echo CASE cold\n\\g'
    prefixes={hashlib.sha256(body.split(marker)[0]+marker).hexdigest() for body in full.values()}
    assert len(prefixes)==30 and not prefixes.intersection(previous)
    return {k:checks if k=='rcheck' else short if k.startswith('rlife') else full for k in STAGES}

def manifest(sql):
    return {'scenarios':grid(),'short':SHORT,'stages':STAGES,
            'files':{stage:{k:hashlib.sha256(blob).hexdigest() for k,blob in sql[stage].items()}
                     for stage in STAGES}}
def frozen(sql):
    return (json.dumps(manifest(sql),indent=2,sort_keys=True)+'\n').encode()

if __name__=='__main__':
    dst=Path(sys.argv[1])
    sql=queries()
    doc=HERE/'inputs.json'
    if not doc.exists():doc.write_bytes(frozen(sql))
    assert doc.read_bytes()==frozen(sql)
    for stage,files in sql.items():
        dest=dst/stage
        if dest.exists():
            assert {p.name:p.read_bytes() for p in dest.glob('*.sql')}==files
        else:old.write(files,dest)
        print(stage,len(files),len(STAGES[stage][2])*STAGES[stage][1]*len(files))
