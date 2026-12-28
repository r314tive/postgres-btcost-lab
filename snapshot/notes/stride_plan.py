"""Short runs in a two-level int4,int8 tree. Do not equate lines with probes."""
import sys,random
from statistics import median
from itertools import accumulate
if __package__:from . import first_plan as f
else:import first_plan as f
d=f.d
p=f.s.r.p
t=f.t
BINS=['base','btleafline','btphasejump','btphaseboth']
NAMES=BINS+['btmeter','btfirstmeter']
SIZES=[26,83,142,237,360,664,1168,2751]
def stream():
    for b,L in ((8,261),(32,1051)):
        for G in [1,4,8,12,16,24,31,32,33,40,48,63,64,80,96,128,160,192,256,512]:
            K=round(30000/G)
            tag=f'stride-b{b}-g{G}'
            ranks=[(G-1)*j//7 for j in range(8)]
            q=dict(tag=tag,k=19,initial=76,n=G*K,width=131,block=b,layout='fan',
                   arms=p.p.ARM,sizes=SIZES,hook=d.c.LIB,hook_build=d.c.BUILD,
                   L=L,per=G,actual=K,ranks=ranks,offsets=[r*K for r in ranks])
            yield tag,p.v.params(q,'stride')
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'walk1').shuffle(order)
        yield tag,dict(q,order=order,reps=3,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    sql=p.v.fixture(q)
    K=q['actual']
    head,tail=sql.split('WITH extra AS (')
    tail=tail[tail.index('REINDEX TABLE t;'):]
    tail=tail.replace(f"count(DISTINCT tenant_id)={q['k']}",f"count(DISTINCT tenant_id)={K}")
    hits=' '.join(f'WHEN pos<={end} THEN {j}'for j,end in enumerate(accumulate(s-1 for s in q['sizes']),1))
    pins=' '.join(f'WHEN i={j+off} THEN {j}' for j,off in enumerate(q['offsets'],1))
    return head+f"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
WITH gen AS (SELECT i, CASE {pins} END AS pin FROM generate_series(1,{q['n']}) i),
mark AS (SELECT i,pin,row_number() OVER (PARTITION BY pin IS NULL ORDER BY i) pos FROM gen)
INSERT INTO t SELECT {p.ID}::bigint+43*i,1+(i-1)%{K},
 rpad('s'||lpad((CASE WHEN pin IS NOT NULL THEN pin {hits} ELSE 900 END)::text,7,'0'),{q['width']},'x'),
 repeat('z',140) FROM mark ORDER BY hashint4(i+147),i;
"""+tail
def render(q):
    setup,probe,labels=d.render1(q,fixture(q))
    return setup,p.keys(q,probe),labels
def read(x):
    assert x['aux_query']==d.AUX
    d.shape(x)
    q=x['params']
    y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
    z=f.s.p.observe(y)
    for part in x['parts']:
        v=part['v']
        for (arm,k,i,m),doc,met in zip(x['labels'][::2],part['plans'][::2],part['plans'][1::2],strict=True):
            if arm=='i':
                val=p.ID+43*(k+q['offsets'][k-1])
                assert doc['Plan']['Index Cond']==f"(id = '{val}'::bigint)"
            if v not in ('btmeter','btfirstmeter'):assert met['Plan']==[]
            elif arm=='i'and i>=0:
                assert len(met['Plan'])==18
                z[v,k,arm][i]['meter']=met['Plan']
    for k in range(1,9):
        for v in ('btmeter','btfirstmeter'):
            assert len({tuple(a['meter'])for a in z[v,k,'i']})==1
        a,b=[z[v,k,'i'][0]['meter']for v in ('btmeter','btfirstmeter')]
        assert a[0]==b[0] and a[5]==b[5] and b[16:]==[0,0]
        for arm in q['arms']:
            assert len({(z[v,k,arm][0]['cost'],z[v,k,arm][0]['path'])for v in q['order']if v!='btphaseboth'})==1
    return z
def cases():
    for tag,x in t.cases('stride_plan',jobs,render):
        assert x['params']['actual']==x['aux']['actual']
        yield tag,x,read(x)
def report(xs):
    for tag,x,z in xs:
        def mid(v,j):
            return median(z[v,k,'i'][0]['meter'][j]for k in range(1,9))
        def val(v,u):
            return median(y[u]for k in range(1,9)for y in z[v,k,'i'])
        print(tag,mid('btmeter',17),mid('btfirstmeter',3),mid('btfirstmeter',4),
              [val(v,'us')for v in BINS],[val(v,'cost')for v in ('base','btphaseboth')],
              [''.join(z[v,k,'native'][0]['path']for k in range(1,9))for v in ('base','btphaseboth')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
