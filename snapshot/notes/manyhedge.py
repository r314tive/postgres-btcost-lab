"""Follow-up trial of the projected mixture. Earlier runs and 16 new transfer settings."""
import sys,hashlib
from fractions import Fraction as F
if __package__:
    from . import skew,manykeys as m,manyblend
else:
    import skew,manykeys as m,manyblend
NAMES=['base','center','blend','hedge']
PREFIX='manyhedge-'
EXTRA=(80,160,320,1000)
def jobs():
    yield from manyblend.jobs()
    for b in (8,32):
        for d in EXTRA:
            for profile in ('skew','sparse'):
                n=16000
                common,rare=(12000,1) if profile=='skew' else (2,1)
                p=dict(family='skew',n=n,distinct=d,profile=profile,common=common,rare=rare,
                       tenants=96,width=1090,seed=.562,mode='generic',rpc=4)
                yield f'new-b{b}-d{d:04d}-{profile}',b,p
def render(p):
    old=m.DISTINCT
    try:
        m.DISTINCT=old+EXTRA
        return m.render(p)
    finally:
        m.DISTINCT=old
def cases():
    for tag,x,z in skew.cases(NAMES,PREFIX,jobs,render):
        meta=x['analyzer']
        log=(skew.ROOT/'checks'/('widecap-8-PASS.txt' if x['block']==8 else 'widecap-32-FAIL.txt')).read_bytes()
        assert meta['version']=='widecap' and meta['patch']==hashlib.sha256((skew.ROOT/'widecap.patch').read_bytes()).hexdigest()
        assert meta['patch'].encode() in log and meta['sha256'].encode() in log
        s={u['attname']:u for u in x['stats']}
        assert s['a']['n_distinct']==s['s']['n_distinct'] and s['a']['correlation']==s['s']['correlation']
        for k,q in z.items():
            assert all(y['match'] for y in q.values())
            assert len({min(y['forced'].values()) for y in q.values()})==1
        yield tag,x,z
def audit():
    rows=list(cases())
    for name,pred in [('custom',lambda t,x:x['params']['mode']=='custom'),('generic',lambda t,x:x['params']['mode']=='generic' and not t.startswith('new-')),('transfer',lambda t,x:t.startswith('new-'))]:
        tests=[(t,k,q) for t,x,z in rows if pred(t,x) for k,q in z.items()]
        for v in NAMES:
            print(name,len(tests),v,sum(q[v]['b'] for t,k,q in tests),max((q[v]['regret'],t,k) for t,k,q in tests),
                  [sum(((q[v]['b']>q['center']['b'])-(q[v]['b']<q['center']['b']))==i for t,k,q in tests) for i in (-1,0,1)])
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=render
        skew.guest_run(analyzer='widecap')
    else:audit()
