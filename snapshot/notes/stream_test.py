"""Compare TID arrays from PG's native table AM with the resumed scan on the same table."""
import sys,hashlib
from pathlib import Path
from collections import Counter
if __package__:
    from . import page_transfer as new
else:
    import page_transfer as new
t=new.t
LIB={8:'392c27d207b7d06cf951745d2b9245cf7a2b239d58520f22036bd962a7c985ee',
    32:'53903078cfd07adfcbbff8f6eab24a647e2a55832b4b18e09e2a2671d054b224'}
BUILD=hashlib.sha256(Path(__file__).with_name('stream_build.py').read_bytes()).hexdigest()
STEPS=(0,1,3,7,31)
def jobs():
    for tag,q in new.jobs():yield tag,dict(q,stream=LIB[q['block']],stream_build=BUILD)
def render(q):
    load=new.fixture(q)+rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_stream.so')),'hex')='{q['stream']}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
CREATE FUNCTION bt_stream(regclass,regclass,regclass,text,bigint,int,int) RETURNS text AS '$libdir/bt_stream','bt_stream'
 LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION bt_stream(regclass,regclass,regclass,text,bigint,int,int) FROM PUBLIC;
"""
    labels=[]
    lines=['BEGIN ISOLATION LEVEL REPEATABLE READ;']
    for k,arg,i,n in new.args(q):
        if k=='null':continue
        for side in (0,-1):
            for quota in STEPS:
                lines.append(f"SELECT json_build_array(json_build_object('diagnostic',true,'Plan',bt_stream('t','t_a','t_by_id',{arg},{i},{side},{quota})::json));")
                labels.append([k,side,quota])
    lines.append('ROLLBACK;')
    return load,'\n'.join(lines)+'\n',labels
def audit(prefix='stream_test',renderer=render,strict=False):
    stats=Counter()
    for tag,x in t.cases(prefix,jobs,renderer):
        expected={k:n for k,arg,i,n in new.args(x['params'])}
        refs={}
        for (k,side,quota),doc in zip(x['labels'],x['parts'][0]['plans']):
            d=doc['Plan']
            assert doc['diagnostic'] and d['answer']==expected[k] and d['work']>0
            if quota==0:
                assert d['pauses']==0
                assert len(set(d['tids']))==len(d['tids'])
                refs[k,side]=d
                stats['native']+=1
                stats['empty']+=not d['tids']
                stats['native TIDs']+=len(d['tids'])
            else:
                ref=refs[k,side]
                assert d['tids']==ref['tids'],(tag,k,side,quota)
                if d['work']!=ref['work']:
                    stats['work mismatch',k,side,d['work']-ref['work']]+=1
                    assert not strict,(tag,k,side,quota,d['work'],ref['work'])
                stats['checked']+=1
                stats['checked TIDs']+=len(d['tids'])
                for field in ('pauses','prim','leaf'):stats[field]+=d[field]
    print(stats)
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
