"""Positive table growth as uncertainty for unknown generic key. No binding-time index access."""
import sys
from collections import Counter,defaultdict
if __package__:
    from . import peek_pin as pp
else:
    import peek_pin as pp
pt,t=pp.pt,pp.t
NAMES=['base','peekfix','peekfee']
def jobs():
    for tag,p in pp.jobs():
        if p['group'] not in ('twins','new'):continue
        vs=NAMES[::1 if p['order'][0]=='base'else -1]
        yield tag,dict(p,order=vs)
    for b,w,k,n in [(8,320,4,4500),(8,280,45,4500),(8,1060,125,9200),(32,1480,4,2100)]:
        for i,group in enumerate(('uniform','avoid','block','fresh')):
            tag=f'b{b}-w{w}-k{k}-n{n}-{group}'
            yield tag,dict(tag=tag,block=b,k=k,width=w,n=n,group=group,shape=group,order=NAMES[::1 if i%2 else -1])
def render(p):
    if p['group'] in ('twins','new'):load=pt.fixture(p)
    elif p['group']=='fresh':load=pt.fixture(dict(p,shape='uniform'))+'ANALYZE t;\n'
    else:load=pp.shape_fixture(p)
    seq=dict(pt.streams(p),cold='RA'*10,cross='C'*5+'XYC'*5)
    return load,*pt.main(p,pt.keys(p),seq)
def cases():
    for tag,x in t.cases('peek_fee',jobs,render):
        refs,auto=pt.summary(x)
        for k in pt.keys(x['params']):
            cost=lambda r:(r['b'],r['path'],r['cost'])
            assert cost(refs['peekfee','custom',k])==cost(refs['peekfix','custom',k]),tag
        yield tag,x,refs,auto
def audit():
    xs=list(cases())
    for group in ('twins','new','uniform','avoid','block','fresh'):
        zs=[z for z in xs if z[1]['params']['group']==group]
        print(group)
        pt.totals(zs,NAMES)
    for name in ('duo','tail','prefix','cold','cross'):
        for v in NAMES:
            rs=[(tag,r) for tag,x,refs,auto in xs for r in auto[v,name]]
            print(v,name,len(rs),*[sum(r[key]for tag,r in rs)for key in ('b','plan_b','total_b','best')],
                 max((r['ratio'],tag,r['k'])for tag,r in rs),sum(r['chosen']=='generic' for tag,r in rs))
if __name__=='__main__':
    if '--guest' in sys.argv:pt.guest(jobs,render)
    else:audit()
