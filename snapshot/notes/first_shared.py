"""Common warm-plan verification. Meter must match the stock route and all costs."""
if __package__:from . import phase_decide as s
else:import phase_decide as s
t=s.t
d=s.d
p=s.p
def cases(name,jobs,render,aux=d.AUX):
    for tag,x in t.cases(name,jobs,render):
        q=x['params']
        assert x['aux_query']==aux and x['aux']['leaves']
        d.shape(x)
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
            for arm in q['arms']:
                assert len({(z[v,k,arm][0]['path'],z[v,k,arm][0]['cost'])for v in ('base','btmeter')})==1
        yield tag,x,z
