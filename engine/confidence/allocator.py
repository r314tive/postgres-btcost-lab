"""Follow-up after discovering the cost of ExecutorEnd on synchronous clients."""
from pathlib import Path
import sys,json
import cases, old, outcomes, spread
# Independent histories for the uninstrumented 2x2 test.
matrix={
    'neighbor':(1082,2,'fresh',1,6,6000),
    'small':(445,12,'fresh',1,7,16000),
    'moderate':(710,8,'fresh',1,7,6000),
    'middle':(803,14,'stale',1,7,16000),
    'rare':(965,1,'fresh',1,7,6000),
    'rarelarge':(1127,4,'fresh',1,7,16000),
    'broad':(1032,77,'fresh',1,7,6000),
    'known':(1160,414,'fresh',1,7,16000),
    'stale':(1175,431,'stale',1,7,6000),
    'many':(1137,501,'drift',35,7,16000),
    'sparse':(16000,2491,False,1120),
    'deep':(1826,3,'stale',1,7,16000),
}
def generation(row):
    return spread.generate(*row) if len(row)==4 else outcomes.make(row)

def write(folder):
    folder=Path(folder)
    def reuse(s,chosen=None):
        return {p.name:p.read_bytes() for p in (folder/s).glob('*.sql') if chosen is None or p.name.split('-')[0] in chosen}
    info=reuse('klimitchecks')
    assert len(info)==24
    for name in ('kpoolcheck','kplusassert'):old.write(info,folder/name)
    mech=reuse('kdiff')
    assert len(mech)==6
    old.write(mech,folder/'kmechanism')
    wire=Path('wire.sql').read_text().replace('lab/conf/wire"','lab/conf/perf"').replace('STEP wire','STEP perf')
    source=cases.timing.BLOCK+Path('lifecycle.sql').read_text()
    sql={name+'-pinned-live.sql':cases.w.once(generation(row).decode(),source,wire).encode()
         for name,row in matrix.items()}
    old.write(sql,folder/'kperf')
    keep=('neighbor','moderate','rare','rarelarge','broad','stale','sparse','many')
    short={k:v.replace(b'lab/conf/perf"',b'lab/conf/horizon"').replace(b'STEP perf',b'STEP horizon') for k,v in sql.items() if k.split('-')[0] in keep}
    assert len(short)==8
    old.write(short,folder/'khorizon')
    old.write({k:v for k,v in sql.items() if k.split('-')[0] in ('rare','stale','sparse','neighbor')}, folder/'kperftest')
    body=Path('poolchecks.sql').read_text()
    old.write({k+'-pinned-live.sql':cases.w.once(generation(row).decode(),source,body).encode() for k,row in matrix.items()
         if k in ('rare','sparse','many','neighbor')},folder/'kpoolerror')
    Path('kperf.json').write_bytes((json.dumps(matrix,indent=1)+'\n').encode())
if __name__=='__main__':write(sys.argv[1])
