"""Counterfactual alignment experiment. Move the last tuple of tenant 87
to tenant 118, preserve the multiset of lengths and all eight answers."""
import sys,random
from statistics import median
from collections import Counter,defaultdict
if __package__:from . import cacheflip_core as c
else:import cacheflip_core as c
hp=c.hp
t=c.t
d=hp.d
NAMES=['base','btvisits','btedgeonly','btmeter']
AUX=d.AUX.replace(' AS actual FROM t',""" AS actual,
       (SELECT json_agg(n ORDER BY tenant_id) FROM (SELECT tenant_id,count(*) AS n FROM t GROUP BY tenant_id) r) AS groups,
       md5(string_agg(concat_ws('|',ctid::text,id,a,pad),';' ORDER BY ctid)) AS same
       FROM t""")
def jobs():
    for src,q in c.s.jobs():
        if not src.startswith('only-b8-d1-'):continue
        order=NAMES.copy();random.Random(src+'corner').shuffle(order)
        for flip in (q['extra'],1-q['extra']):
            tag=src+'-swap'+str(flip)
            yield tag,dict(q,tag=tag,source=src,swap=flip,order=order[::(-1 if flip else 1)],reps=11,meter=d.PLUGIN['8'])
def fixture(q):
    sql=c.s.render(dict(q,tag=q['source']))[0]
    old='CASE WHEN i=32756 AND '
    assert sql.count(old)==1
    sql=sql.replace(old,f"CASE WHEN i=32726 AND {q['swap']}=1 THEN 118 WHEN i=32756 AND ")
    sql=sql.replace('tenant_id=1+(i-1)%127 OR i=32756','tenant_id=1+(i-1)%127 OR i=32756 OR i=32726')
    return sql+rf"""
SELECT 1 / ((count(*)=1 AND bool_and(tenant_id={118 if q['swap']else 87}
   AND a=rpad('s0000900',126,'x')))::int) AS check_moved FROM t WHERE id={hp.p.ID}+43::bigint*32726 \gset
"""
def render(q):
    setup,probe,labels=d.render1(q,fixture(q))
    return setup,hp.p.keys(q,probe),labels
def cases():
    for tag,x in t.cases('cacheflip_pivot',jobs,render):
        q=x['params']
        assert x['aux_query']==AUX and q['actual']==x['aux']['actual']
        assert x['physical'][-1]['relpages']==128
        assert [x['aux']['groups'][j-1] for j in (87,118)]==([257,258]if q['swap'] else [258,257])
        z=defaultdict(list)
        for row in x['parts']:
            v=row['v']
            for (arm,k,i,m),doc,met in zip(x['labels'][::2],row['plans'][::2],row['plans'][1::2],strict=True):
                u=hp.p.p.s.h.s.measure(doc,arm,1)
                if v!='btmeter':assert met['Plan']==[]
                elif arm=='i':
                    assert len(met['Plan'])==len(d.COUNTERS)
                    u.update(zip(d.COUNTERS,met['Plan']))
                if i>=0:z[v,k,arm].append(u)
        assert len(z)==len(q['arms'])*8*len(NAMES)
        for (v,k,arm),rr in z.items():
            assert len(rr)==q['reps'] and len({c.plan(u)for u in rr})==1
            base=z['base',k,rr[0]['path']][0]
            assert rr[0]['b']==base['b'] and rr[0]['search']==base['search']
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        q=x['params']
        print(tag,x['stats'][-1]['correlation'],x['aux']['leaves'][86][:2])
        for k in (4,8):
            u=z['btmeter',k,'i'][0]
            print(k,[u[key]for key in ('search','pages','forced2','b')],
                  [median(r['us']for r in z['base',k,a])for a in ['a','i','ba','bi']],
                  [(v,z[v,k,'native'][0]['path'],z[v,k,'i'][0]['cost'])for v in NAMES[:3]])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
