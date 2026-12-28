"""Vary only the placement of two small ids or which leaves keep singleton survivors."""
import random,sys
from statistics import median
if __package__:from . import first_plan as f
else:import first_plan as f
d=f.d
t=f.t
s=f.s
NAMES=['base','btmeter','btfirstpeek','btfirstboth']
def stream():
    for b,L,M,w in [(8,261,53,156),(32,1051,49,132)]:
        for gap in (0,1):
            for mode in ('few','many'):
                tag=f'cross-b{b}-gap{gap}-{mode}'
                q=dict(tag=tag,k=19,initial=76,n=M*L,width=w,block=b,layout=mode,
                  arms=s.p.ARM,sizes=[19,48,103,166,327,589,1161,2835],hook=d.c.LIB,
                  hook_build=d.c.BUILD,L=L,m=M,gap=gap,offsets=[0]*8)
                yield tag,s.r.p.v.params(q,'cross')
    for tag,q in f.sparse.stream():
        if q['m'] not in (20,30):continue
        L=q['L'];m=q['m']
        tag=tag.replace('sparse','single')
        yield tag,dict(q,n=L+m*(3*L+2),tag=tag,stage='single')
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,reps=3,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    L=q['L'];m=q['m']
    if q['stage']=='single':
        sql=f.sparse.fixture(dict(q,n=L+m*(3*L+4)))
        old=L+m*(3*L+4)
        assert sql.count(f'IN (0,{L-1})')==2
        return sql.replace(f'IN (0,{L-1})','IN (0)').replace(f'count(*)={old} AND count(DISTINCT id)={old}',f"count(*)={q['n']} AND count(DISTINCT id)={q['n']}").replace(f'ELSE {L+2} END',f'ELSE {L+1} END')
    n=q['n'];w=q['width']
    gap=q['gap']
    base=(1+gap)*L;last=3+2*gap
    swap=int(q['layout']=='many')
    groups=m+2+gap
    hdr=d.s.init(q)
    tail=d.v.fixture(dict(q,layout='fan')).split('ANALYZE t(a,id);',1)[1]
    assert tail.count('count(DISTINCT tenant_id)=19')==1
    tail=tail.replace('count(DISTINCT tenant_id)=19',f'count(DISTINCT tenant_id)={groups}')
    opts=['WHEN code BETWEEN 1 AND 8 THEN code']
    end=0
    for k,c in enumerate(q['sizes'],1):
        end+=c-1
        opts.append(f'WHEN pos<={end} THEN {k}')
    # All leaf endpoints and per-tenant frequencies agree. Assign ids
    # -4 and 20 to opposite groups; all eight targets are between them.
    # Non-tail slots of the two constructions, in physical id order.
    if not gap:
        special=f'WHEN i={L-2} THEN -4 WHEN i={L-1} THEN 20 WHEN i={L} THEN 30'
        owners=f'WHEN i={L-2} THEN {2+swap} WHEN i={L-1} THEN {3-swap} WHEN i={L} THEN 3'
    else:
        special=f"""WHEN i={L} THEN -3 WHEN i={L+1} THEN -2
                   WHEN i={2*L-3} THEN -4 WHEN i={2*L-2} THEN 20
                   WHEN i={2*L-1} THEN 30 WHEN i={2*L} THEN 40"""
        owners=f"""WHEN i={2*L-3} THEN {3+swap} WHEN i={2*L-2} THEN {4-swap}
                   WHEN i={2*L-1} THEN 4 WHEN i={2*L} THEN 5 WHEN i>={L} THEN 2"""
    return hdr+rf"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
WITH stream AS (SELECT
     CASE WHEN i<=8 THEN i {special} ELSE 10000+i END AS code,
     CASE WHEN i>{base} THEN {last}+(i-{base})/{L} {owners} ELSE 1 END AS t0
   FROM generate_series(1,{n}) i),
mark AS (SELECT *,row_number() OVER(PARTITION BY code BETWEEN 1 AND 8 ORDER BY code) AS pos FROM stream)
INSERT INTO t SELECT 3100000019::bigint+43*code,t0,
 rpad('s'||lpad((CASE {' '.join(opts)} ELSE 900 END)::text,7,'0'),{w},'x'),repeat('z',140)
FROM mark ORDER BY hashint4(code+147),code;
REINDEX TABLE t;
VACUUM (PARALLEL 0) t;
ANALYZE t(a,id);
"""+tail
def render(q):return d.render1(q,fixture(q))
def cases():
    common={}
    for tag,x,z in f.h.cases('first_extra',jobs,render,f.AUX):
        q=x['params'];aux=x['aux'];data=aux['leaves'];L=q['L'];m=q['m']
        sig=([row[:2]for row in data],aux['frequencies'],aux['visible'],x['stats'],[{k:a for k,a in v.items()if k!='relfilenode'}for v in x['physical']])
        if q['stage']=='single':
            assert [row[4]for row in data]==[L]+([L,1,1,L,L] if q['layout']=='wide'else [1,L,L,1,L])*m
            sig+=(aux['firstleaf'],)
        else:
            assert len(data)==m and all(r[4]==L for r in data)
            if q['gap']:sig+=(aux['firstleaf'],)
        assert sig==common.setdefault((q['stage'],L,q.get('gap')),sig),tag
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        q=x['params']
        print(tag,{tuple(z['btmeter',k,'i'][0][i] for i in ('search','pages','forced2','b'))for k in range(1,9)},
              [z[v,6,'i'][0]['cost'] for v in NAMES],
              [median(u['us']for k in range(1,9)for u in z[v,k,'i'])for v in ('base','btfirstboth')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,f.AUX)
    else:report(list(cases()))
