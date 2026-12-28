"""Trace both candidate accesses on identical arguments, growth shapes and transfer points."""
import sys
if __package__:
    from . import peek_trial as pt
else:
    import peek_trial as pt
t,gs=pt.t,pt.gs
NAMES=['base','peek','peekboth']
DESIGN=((8,84,8,900),(8,136,18,2400),(8,220,75,18000),(8,1016,200,6000),
        (32,1480,4,2100),(32,700,110,4000),(32,1080,180,12000),(32,950,500,6800))
def jobs():
    for tag,p in pt.jobs():
        yield tag,dict(p,group='twins',order=NAMES[::1 if p['n']==4500 else -1])
    for i,(b,w,k,n) in enumerate(DESIGN):
        tag=f'b{b}-w{w}-k{k}-n{n}'
        yield tag,dict(tag=tag,block=b,k=k,width=w,n=n,group='new',shape='uniform',order=NAMES[::1 if i%2 else -1])
    for tag,p in gs.jobs():
        yield tag,dict(p,group='swap',order=NAMES[::1 if p['order'][0]=='base' else -1])
def render(p):
    if p['group']!='swap':return pt.render(p)
    load,_,_=gs.render(p)
    args={k:f"rpad('{g:06d}',{p['width']},'q'),{i}"for k,g,i in [('X',15001,15001),('R',9000,9000),('A',39999,9000)]}
    return load,*pt.main(p,args,{})
def cases():
    for tag,x in t.cases('peek_dual',jobs,render):
        yield tag,x,*pt.summary(x)
def audit():
    xs=list(cases())
    for tag,x,refs,auto in xs:
        p=x['params']
        if p['group']=='swap':continue
        print(tag,[(k,r['path'],r['b'],r['best'],r['plan_b'],[(w[7],w[1],w[2],w[4])for w in r['trace']])for k in 'XCA'for r in [refs['peekboth','custom',k]]])
    for g in ('twins','new','swap'):
        print(g)
        pt.totals([row for row in xs if row[1]['params']['group']==g],NAMES)
if __name__=='__main__':
    if '--guest' in sys.argv:pt.guest(jobs,render)
    else:audit()
