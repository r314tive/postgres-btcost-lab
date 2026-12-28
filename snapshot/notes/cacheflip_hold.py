"""Frozen transfer of an MCV guard for generic text plans. Two replays,
six new one-cell pairs and two negative controls. First and last measured
protocols share their execution counters, not a prepared statement."""
import inspect,sys,random
from statistics import median
from collections import Counter
if __package__:from . import cacheflip_test as prev
else:import cacheflip_test as prev
c=prev.c
g=prev.g
NAMES=['base','btvisits','btvalue','btvisitvalue']
ANCHOR=('flip-b8-d3-x1','flip-b32-d5-x1')
DESIGN=(
 (8,91,146,23,[2,12,23,85,324,427,1079,2978]),
 (8,126,194,61,[8,17,37,229,430,672,3401,5287]),
 (8,147,213,181,[10,18,70,260,592,649,2096,7426]),
 (32,23,230,18,[3,10,26,54,331,420,1138,3710]),
 (32,31,202,38,[4,18,40,113,480,555,2102,5162]),
 (32,46,120,146,[7,16,82,334,701,820,3461,7360]),
 (8,107,208,None,[3,24,51,101,135,222,482,719]),
 (32,39,144,None,[4,19,53,117,185,334,516,974]))
def jobs():
    for tag,q in g.stream():
        if tag in ANCHOR:yield tag,c.sample(dict(q,plate='replay'),NAMES)
    env=dict(vars(g),DESIGN=DESIGN)
    exec(inspect.getsource(g.stream),env)
    for tag,q in env['stream']():
        name=tag.replace('flip-','hold-')
        yield name,c.sample(dict(q,tag=name,group=q['group'].replace('flip-','hold-'),
                        salt=q['salt']+1947,plate='new' if q['stage']=='flip'else 'control'),NAMES)
def render(q):return c.render(q,g.fixture(q),clean=True)
def cases():yield from c.cases('cacheflip_hold',jobs,render,versions=NAMES)
def report(xs):
    for group in ('replay','control','new',8,32,None):
        rr=[r for r in xs if r[1]['params']['plate']==group or (r[1]['params']['plate']!='replay'and group in (None,r[1]['params']['block']))]
        if not rr:continue
        print(group,len(rr),NAMES)
        for mode in c.MODES:
            print(mode,[round(sum(c.duration(row,v,a,b,mode) for row in rr for a,b in c.CELLS),2)for v in NAMES])
        print('custom counts',[sum(row[3][v,a,b]for row in rr for a,b in c.CELLS) for v in NAMES])
    for t,x,z,cnt,f,trace in xs:
        print(t,[f[v,'generic','native',1][0]['path'] for v in NAMES],[[cnt[v,a,b]for a,b in c.CELLS]for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render)
    else:report(list(cases()))
