"""Bench the value of one bit on a real hot PG instance, measured and priced separately."""
import random,sys,re
from statistics import median
if __package__:
    from . import first_shared as h,first_sparse as sparse,first_unseen as unseen,phase_hidden as hidden
else:import first_shared as h,first_sparse as sparse,first_unseen as unseen,phase_hidden as hidden
t=h.t
s=h.s
d=s.d
BINS=['base','btphaseprice','btfirstpeek','btfirstmax','btphaseboth','btfirstboth']
NAMES=BINS+['btmeter']
AUX=d.AUX.replace(' AS actual FROM t',""" AS actual,
 md5(string_agg(ctid::text||':'||id::text||':'||a,',' ORDER BY id)) AS visible,
 (SELECT json_agg(n ORDER BY tenant_id) FROM
 (SELECT tenant_id,count(*) n FROM t GROUP BY tenant_id)g) AS frequencies,
 (SELECT json_agg(json_build_array(tenant_id,id) ORDER BY tenant_id,id)
    FROM (SELECT tenant_id,id FROM t ORDER BY tenant_id,id
          LIMIT CASE WHEN current_setting('block_size')::int=8192 THEN 261 ELSE 1051 END) head) AS firstleaf
 FROM t""")
def stream():
    for tag,q in hidden.jobs():yield tag,dict(q,stage='hidden')
    yield from sparse.stream()
    yield from unseen.stream()
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order-first').shuffle(order)
        yield tag,dict(q,order=order,reps=3,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    return {'sparse':sparse.fixture,'hidden':s.e.fixture,'first_unseen':unseen.fixture}[q['stage']](q)
def render(q):
    load,probe,labels=d.render1(q,fixture(q))
    return load,s.r.p.keys(q,probe),labels
def cases():
    common={}
    for tag,x,z in h.cases('first_plan',jobs,render,AUX):
        q=x['params'];aux=x['aux'];data=aux['leaves'];L=q['L']
        assert len(aux['firstleaf'])==data[0][4]==L
        assert list(sorted(aux['firstleaf']))==aux['firstleaf']
        if q['stage']=='sparse':
            m=q['m']
            assert len(data)==1+5*m and aux['frequencies']==[L]+[L+2,L+2,L]*m
            assert [row[4]for row in data]==[L]+([L,2,2,L,L] if q['layout']=='wide'else [2,L,L,2,L])*m
        if q['stage']=='first_unseen':
            assert q['groups']==aux['frequencies']
        else:
            sig=([row[:4] for row in data],aux['visible'],x['stats'],[{k:a for k,a in v.items()if k!='relfilenode'}for v in x['physical']])
            if q['stage']=='sparse':sig+=(aux['firstleaf'],aux['frequencies'])
            assert sig==common.setdefault((q['stage'],q['n']),sig),tag
        for part in x['parts']:
            for (arm,k,i,meter),doc in zip(x['labels'][::2],part['plans'][::2],strict=True):
                if arm=='i':
                    val=s.r.p.ID+43*(k+q['offsets'][k-1])
                    assert doc['Plan']['Index Cond']==f"(id = '{val}'::bigint)"
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        q=x['params']
        print(tag,{tuple(z['btmeter',k,'i'][0][i] for i in ('search','pages','forced2','b'))for k in range(1,9)},
              [z[v,6,'i'][0]['cost'] for v in BINS],
              [median(u['us']for k in range(1,9)for u in z[v,k,'i'])for v in ('base','btphaseboth')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
