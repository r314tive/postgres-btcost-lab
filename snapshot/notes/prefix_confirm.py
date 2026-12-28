"""Fresh, disjoint cases for literal singleton arrays with a third index."""
import sys
if __package__:from . import prefix_suite as c
else:import prefix_suite as c
NAMES=['base','project','btgrowidx','btadvance','btmissonly','btmiss']
DESIGN=((8,14912,17,1008,4),(8,23107,29,1001,1.1),(8,28659,79,973,4),
        (32,24951,29,1017,1.1),(32,35118,73,968,4),(32,15439,41,990,4))
def jobs():
    for t,q in c.jobs():
        if t in ('t001744','t002439','prefix-refresh-0'):
            yield t,c.sample(t,q['block'],q['p'],'replay',NAMES)
    for idx,(b,n,d,w,rpc)in enumerate(DESIGN):
        for j in (0,1):
            tag=f'confirm-b{b}-set{idx}-x{j}'
            p=dict(family='wide',n=n,distinct=d,seed=.174686+idx*.03149,width=w,layout='sorted',
                   stats='default'if j and idx%3==0 else'stale',mode='generic' if j and idx%3==1 else'custom',
                   rpc=rpc,vacuum=idx%2==0,extra=True)
            if j and idx%3==2:p['width']=1021
            yield tag,c.sample(tag,b,p,'confirm',NAMES)
render=c.render
def cases():yield from c.cases('prefix_confirm',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render)
    else:c.report(list(cases()),NAMES)
