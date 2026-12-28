"""Index density residuals under append-only drift with unchanged pg_statistic."""
from fractions import Fraction
import sys
if __package__:
    from . import cache_probe as cp
else:
    import cache_probe as cp
m,t=cp.m,cp.t
def jobs():
    for tag,p in m.jobs():
        yield tag,dict(p,order=['surplus','base'] if p['stale'] else ['base','surplus'])
def cases():
    for tag,x in t.cases('surplus',jobs,cp.sql):
        assert x['aux_query']==m.AUX
        z,refs,c=cp.summarize(x)
        for k in m.KEYS:
            k='absent' if k=='A' else k
            for arm in ('key','id'):
                assert c['base',k,arm]==c['surplus',k,arm]
        yield tag,x,z,refs,c
def excess(x):
    p={r['relname']:r for r in x['physical']}
    b=x['params']['block']*1024
    return tuple(round(p['t']['reltuples']-p[k]['reltuples']*(p[k]['bytes']/b)/p[k]['relpages'],2)for k in ('t_a','t_by_id'))
def audit():
    allx=list(cases())
    for tag,x,z,refs,c in allx:
        print(tag,excess(x),[(v,sum(r['b']for h in m.STARTS for r in z[v,'auto',h]),refs[v,'force_custom_plan','T']['b']) for v in ('base','surplus')])
    for v in ('base','surplus'):
        for st in (False,True):
            rs=[(tag,r,min(c[v,r['key'],u] for u in ('key','id')))for tag,x,z,refs,c in allx if st==x['params']['stale']for h in m.STARTS for r in z[v,'auto',h]]
            print(v,st,sum(r['b']for tag,r,b in rs),sum(b for tag,r,b in rs),max((Fraction(r['b'],b),tag,r['start'],r['key'],r['b'],b)for tag,r,b in rs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,cp.sql,m.AUX)
    else:audit()
