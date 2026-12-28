"""Measure a standalone ANALYZE on independently rebuilt copies. No server changes."""
import inspect,sys,json
from pathlib import Path
if __package__:
    from . import refresh_compare as r,horizon_pq as pq
else:import refresh_compare as r,horizon_pq as pq
t=r.t
NAMES=['base']
CLIENT=['06986eefb152c35bc7e6b9509be073f9e5312a883b8b1ed36f68895c1cbf4a45',
        '3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d']
def jobs():
    designs=[q for _,q in r.jobs()if not q['fresh']]
    for j in range(3):
        for q in designs[::1-2*(j%2)]:
            tag='fee%d-p%d'%(j,q['pair'])
            yield tag,dict(q,tag=tag,client=CLIENT,order=['base'],rep=j)
def render(q):
    return r.f.load(q),'@ANALYZE t;\n',[['fee']]
def guest():
    src=inspect.getsource(t.guest)
    a=src.index('        raw=sql(probe)')
    b=src.index("        rec['parts'].append",a)
    src=src[:a]+"""        client=HOME/'b8'
        exe=client/'horizon-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,client/'inst/lib/libpq.so')]==p['client']
        plans=parse(run([exe],probe,timeout=125))
        rec['updated_rel']=json.loads(sql(PHYS))
        rec['updated_stats']=json.loads(sql(STATS))
"""+src[b:]
    env=dict(vars(t));exec(src,env);env['guest'](jobs,render)
def cases():
    assert pq.fingerprint()=='7e1c5baa31d241cdd31223ba6e62f72ef8f928983124ead83cacf2ee914c0f73'
    for tag,x in t.cases('refresh_fee',jobs,render):
        q=x['params']
        assert len(x['parts'])==1 and x['parts'][0]['v']=='base'
        elapsed=x['parts'][0]['plans'][0]['Plan']['ns']/1000
        assert elapsed>0
        yield tag,x,elapsed
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:
        for tag,x,y in cases():print(tag,round(y))
