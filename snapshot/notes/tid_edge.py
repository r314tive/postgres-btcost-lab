"""Change one leading-key cell, using real ANALYZE. No override or stale
statistic. Both binary paths see each unchanged, fully analyzed table.
Independent answer-checked custom-plan crossover, then forced controls."""
import random,sys,inspect,hashlib
from statistics import median
from collections import defaultdict
if __package__:from . import tid_ndv as n
else:import tid_ndv as n
c=n.c;t=n.t;hp=n.hp;ARMS=n.ARMS
NAMES=['base','bttidndv']
def jobs():
    for b,L,levels in ((8,261,[78,115,142,180]),(32,1051,[20,31,37,48])):
        for j,leaves in enumerate(levels):
            group=f'boundary-b{b}-d{j}'
            N=leaves*L-L//3
            k=leaves+1
            g=N//k
            ranks=[(g-1)*((5*i+2*j)%8)//7 for i in range(8)]
            sizes=[v+j*(3+i)for i,v in enumerate([32,76,108,151,195,268,345,612])]
            order=NAMES.copy();random.Random(group+'bin').shuffle(order)
            for extra in ((0,1) if j%2==0 else (1,0)):
                tag=group+'-x'+str(extra)
                q=dict(tag=tag,k=19,initial=76,n=N,width=[154,223,136,260][j],block=b,layout='fan',
                       arms=hp.p.p.ARM,sizes=sizes,hook=hp.d.c.LIB,hook_build=hp.d.c.BUILD,
                       L=L,per=g,actual=k+extra,ranks=ranks,offsets=[r*k for r in ranks],
                       panel='above' if extra else 'below',group=group,extra=extra,leaves=leaves)
                assert max(i+v for i,v in enumerate(q['offsets'],1))<N
                yield tag,dict(hp.p.v.params(q,'boundary'),order=order[::(-1 if extra else 1)],runs=9,reps=5,client=c.u.pr.CLIENT[str(b)])
def render(q):
    K=q['leaves']+1
    setup,probe,labels=n.render(dict(q,tag=q['group']))
    old='1+(i-1)%'+str(q['actual'])+','
    assert setup.count(old)==1
    new=f"CASE WHEN i={q['n']} AND {q['extra']}=1 THEN {K+1} ELSE 1+(i-1)%{K} END,"
    setup=setup.replace(old,new).replace('hashint4(i+1967)','hashint4(i+2701)')
    # Verify the exceptional cell is outside all queries and every other
    # tenant value is identical. Hash the entire heap except tenant_id.
    setup+=rf"""
ANALYZE t(tenant_id);
WITH rows AS (SELECT ((id-{hp.p.ID})/43)::int AS i,tenant_id,a FROM t)
SELECT 1 / ((count(*)={q['n']} AND bool_and(tenant_id=1+(i-1)%{K} OR i={q['n']})
    AND bool_and(i<>{q['n']} OR (tenant_id=(CASE WHEN {q['extra']}=1 THEN {K+1} ELSE 1+(i-1)%{K} END)
    AND a=rpad('s0000900',{q['width']},'x'))))::int) AS shape_ok FROM rows \gset
"""
    return setup,probe.split('--REFRESH--')[0],[r[1:]for r in labels if r[0]=='stale']
AUX="""SELECT md5(string_agg(concat_ws('|',ctid::text,id,a,pad),';' ORDER BY ctid)) AS same,
              count(DISTINCT tenant_id) AS actual, max(tenant_id) AS highest FROM t"""
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        ordinary,control=probe.split('--FORCED--')
        wire,inspect=ordinary.split('--BOUNDARY--')
        assert 'LOAD' not in ordinary and 'lab.path' not in ordinary
        raw=run([exe],wire,timeout=125)+sql(inspect)+sql(control)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render,AUX)
def cases():
    for tag,x in t.cases('tid_edge',jobs,render):
        q=x['params'];z=defaultdict(list);p={};raw={};f=defaultdict(list)
        assert x['aux_query']==AUX
        assert x['aux']['actual']==x['aux']['highest']==q['actual']
        assert next(r['n_distinct'] for r in x['stats']if r['attname']=='tenant_id')==q['actual']
        for part in x['parts']:
            v=part['v']
            for (kind,i,h,arm,k),doc in zip(x['labels'],part['plans'],strict=True):
                if kind=='forced':
                    mode,act,key,rep=i,h,arm,k
                    u=hp.p.p.s.h.s.measure(doc,act,1)
                    if rep>=0:f[v,mode,act,key].append(u)
                elif h==2:
                    u=hp.d.c.read(doc)
                    assert u['n']==1
                    if i>=0:p[v,arm,k]=u
                elif k:
                    assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                    if i>=0:
                        val=doc['Plan']['ns']/1000
                        z[v,arm,i,h].append(val);raw[v,arm,i,h,k]=val
                else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==2*len(ARMS)*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==2*8*len(ARMS) and len(raw)==8*len(z)
        assert len(f)==2*8*(8+4*(len(ARMS)-1))
        for (v,arm,act,k),rr in f.items():
            assert len(rr)==(q['reps']if arm=='off'else 1)
            assert len({(u['path'],u['cost'],u['n'],u['b'])for u in rr})==1
            u=rr[0]
            assert u['b']==f['base','off',u['path'],k][0]['b']
        for (v,arm,k),u in p.items():
            ref=f[v,arm if u['path'] in ('a','ba','i','bi') else 'off',u['path'],k][0]
            assert all(ref[j]==u[j] for j in ('path','cost','b'))
            if v=='base' or arm=='off':
                assert all(u[j]==p['base','off',k][j] for j in ('path','cost','b'))
        yield tag,x,z,p,f,raw
def report(xs):
    print(ARMS)
    for tag,x,z,p,f,raw in xs:
        q=x['params']
        print(tag,q['actual'],x['physical'][-1]['relpages'],[f[v,arm,'i',1][0]['cost'] for v,arm in [('base','off'),('bttidndv','fit'),('bttidndv','scale')]],
              [''.join(p['bttidndv',a,k]['path'] for k in range(1,9)) for a in ('off','prior','fit','scale')])
    for v in NAMES:
        data=n.table(xs,v)
        print(v,[round(sum(r[a]for r in data.values()),2)for a in ARMS])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
