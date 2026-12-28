"""Frozen 0.005535105432014661 us per forced position. Challenge both capacity
and occupancy models after one warm baseline pilot. No refit on these cases."""
import sys,random
from statistics import median,mean
if __package__:from . import jointleaf_plan as p
else:import jointleaf_plan as p
t=p.t
d=p.d
BETA=0.005535105432014661
NAMES=['base','btleafline','btmeter']
DESIGN=[(8,21,116,23168),(32,64,208,50312)]
def jobs():
    for b,k,w,n in DESIGN:
        for layout in ['grow','mixed']:
            for build in ['bulk50','bulk65','bulk90','bulk100','append','headfirst','tailfirst']:
                tag=f'fill-b{b}-{layout}-{build}'
                order=NAMES.copy();random.Random(tag).shuffle(order)
                q=dict(tag=tag,k=k,initial=4*k,n=n,width=w,block=b,layout=layout,arms=['i'],
                       sizes=p.SIZES,hook=d.c.LIB,hook_build=d.c.BUILD,build=build,
                       offsets=[0,90000+8*n,90000+16*n,90000+32*n]*2)
                yield tag,dict(p.v.params(q,'fill'),order=order,meter=d.PLUGIN[str(b)],reps=9)
def fixture(q):
    sql=p.fixture(q)
    build=q['build']
    old='REINDEX TABLE t;'
    assert sql.count(old)==1
    if build.startswith('bulk'):
        return sql.replace(old,f'ALTER INDEX t_by_id SET (fillfactor={int(build[4:])});\n'+old)
    if build=='append':return sql.replace(old,'REINDEX INDEX t_a;')
    n=q['n']
    threshold=1 if q['layout']=='mixed' else n//8
    test='tenant_id<='+str(threshold) if build=='headfirst'else 'tenant_id>'+str(threshold)
    assert sql.count('WITH extra AS')==1 and sql.count('INSERT INTO t SELECT 3100000019::bigint+43*CASE')==1
    return sql.replace('WITH extra AS','CREATE TEMPORARY TABLE incoming (LIKE t);\nWITH extra AS').replace(
        'INSERT INTO t SELECT 3100000019::bigint+43*CASE','INSERT INTO incoming SELECT 3100000019::bigint+43*CASE').replace(old,f"""
INSERT INTO t SELECT * FROM incoming WHERE {test};
REINDEX INDEX t_by_id;
INSERT INTO t SELECT * FROM incoming WHERE NOT ({test});
REINDEX INDEX t_a;
DROP TABLE incoming;
""")
def render(q):
    load,probe,labels=d.render1(q,fixture(q))
    return load,p.keys(q,probe),labels
def cases():
    for tag,x in t.cases('jointleaf_fill',jobs,render):
        assert x['aux_query']==d.AUX
        d.shape(x)
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=p.p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
        yield tag,x,z
def series(xs):
    for tag,x,z in xs:
        q=x['params'];pg=x['physical'][-1]
        assert pg['relname']=='t_by_id'and pg['reltuples']==q['n']
        size=1024*q['block'];cap=(size-48-size//10)//28
        pilot=z['base',1,'i'][0]
        n=max(0,pilot['b']-2*pilot['search']-2)
        avg=pg['reltuples']/(pg['relpages']-2)
        # Keep key 1 (the pilot) entirely out of error estimates.
        for j in range(2,9):
            m=z['btmeter',j,'i'][0]
            y=median(u['us']for u in z['base',j,'i'])-median(u['us']for u in z['btleafline',j,'i'])
            yield dict(tag=tag,j=j,build=q['build'],layout=q['layout'],n=n,cap=n*cap,avg=n*avg,f=m['forced2'],y=y)
def report(rows):
    for col in ('cap','avg','f'):
        print(col,'MAE positions',round(mean(abs(u[col]-u['f'])for u in rows)),
              'pred, realized, MAE, max',round(sum(BETA*u[col]for u in rows),2),sum(u['y']for u in rows),
              round(mean(abs(BETA*u[col]-u['y'])for u in rows),3),max((round(abs(BETA*u[col]-u['y']),2),u['tag'],u['j'])for u in rows))
    for b in sorted({u['build']for u in rows}):
        rr=[u for u in rows if u['build']==b]
        print(b,[round(mean(abs(u[col]-u['f'])for u in rr))for col in ('cap','avg')],[round(mean(abs(BETA*u[col]-u['y'])for u in rr),2)for col in ('cap','avg','f')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(series(list(cases()))))
