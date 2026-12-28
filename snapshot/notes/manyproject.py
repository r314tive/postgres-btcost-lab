"""Rerun the generic families against the full no-increase interval."""
import sys
if __package__:
    from . import skew,manyhedge as h
else:
    import skew,manyhedge as h
NAMES=['base','hedge','project']
PREFIX='manyproject-'
def jobs():
    for tag,b,p in h.jobs():
        if p['mode']=='generic':yield tag,b,p
def cases():
    refs={tag:(x,z) for tag,x,z in h.cases() if x['params']['mode']=='generic'}
    for t,x,z in skew.cases(NAMES,PREFIX,jobs,h.render):
        y,w=refs[t]
        assert all(x[k]==y[k] for k in ('analyzer','physical','probe','stats','params','setup'))
        for k,q in z.items():
            for v in ('base','hedge'):assert q[v]['b']==w[k][v]['b']
            assert all(i['match'] for i in q.values())
            assert len({min(i['forced'].values()) for i in q.values()})==1
        yield t,x,z
def audit():
    tests=list(cases())
    assert len(tests)==34
    for new in (False,True):
        rows=[(t,k,q) for t,x,z in tests if t.startswith('new-')==new for k,q in z.items()]
        for v in NAMES:
            print('new',new,len(rows),v,max((q[v]['regret'],t,k) for t,k,q in rows),sum(q[v]['b'] for t,k,q in rows),
                 [sum(((q[v]['b']>q['base']['b'])-(q[v]['b']<q['base']['b']))==i for t,k,q in rows) for i in (-1,0,1)])
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=h.render
        skew.guest_run(analyzer='widecap')
    else:audit()
