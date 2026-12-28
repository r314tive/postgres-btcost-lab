"""Primary comparison: gate versus native, sum of per-case median P+E.
All 8 x 3 x 12 decisions, no adversarial targeting of the seed in this series.
"""
import sys
if __package__:
    from . import cache_core as c,cache_data as d
else:import cache_core as c,cache_data as d
NAMES=c.NAMES
ARMS=['native','transfer','gate','sham','split','soft','four']
STATES=['cold','hot','index','heap','only_a','only_i','half','scattered','a','i','same_a','same_i']
def jobs():
    for tag,q in d.jobs():
        yield tag,c.params(dict(q,suite='resident_holdout',reps=5,keys=list(d.keys(q)),states=STATES,arms=ARMS))
def render(q):
    return c.batch(q,d.fixture(q),d.keys(q))
def verify(q,m):
    for k,masks in m.items():
        a,i=d.positions(q,k)
        n=q['per_page']
        def pages(seq):return {(z-1)//n for z in seq}
        def true(name):return {j for j,v in enumerate(masks[name])if v=='1'}
        assert pages(a)==true('a') and pages(i)==true('i')
        assert pages(set(a)&set(i))==true('joint')
        assert set(map(int,masks['occupancy'].split(',')))=={n}
        for col in ('a','i'):
            known=true(col);same=true('same_'+col)
            assert len(known)==len(same)
            assert len(known&same)==max(0,2*len(same)-q['pages'])
def cases():
    for tag,x in c.t.cases('cache_hold',jobs,render):
        m,z=c.observed(x);verify(x['params'],m)
        yield tag,x,m,z
if __name__=='__main__':
    if '--guest'in sys.argv:c.t.guest(jobs,render)
    else:
        for tag,x,m,z in cases():print(tag,len(z))
