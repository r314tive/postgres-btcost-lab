"""Frozen comparison of keep vs packed. Secondary single and scaled.
T punishes an unconditional switch. Near the materialization limit F/G/J return 7,16,17 copies.
W needs the seventeenth candidate to find its only answer in some orderings."""
import sys
if __package__:from . import tail_retain as r
else:import tail_retain as r
s=r.s
t=s.t
h=s.h
NAMES=s.NAMES
ARMS=['auto','a','i','packed','fixed','scaled','single','keep']
SEQ={'cold_flip':'XYUYXXY','warm_flip':'XYUYXXY','warm_safe':'NUZUUNZ',
     'cold_cut':'FGJWCEH','warm_cut':'FGJWCEH','cold_trap':'TTPEYHC','warm_trap':'TTPEYHC'}
DESIGN=[(8,1,192,8183,1600,20,660,'stripe'),(32,3,452,14637,4907,41,353,'mix'),
        (8,11,312,16647,2907,86,147,'cluster'),(32,27,136,20811,7153,211,133,'stripe'),
        (8,61,72,30301,5857,502,817,'mix'),(32,113,332,12541,2501,960,241,'cluster'),
        (8,223,88,22807,3901,1803,319,'mix'),(32,441,176,16847,3317,3558,599,'stripe')]
original=s.groups
def groups(q):
    if not q['tag'].startswith('stress'):return original(q)
    l,sm=q['large'],q['small']
    return dict(original(q),T=(sm,2*l,1),F=(l,7,7),G=(l,16,16),J=(l,17,17),W=(l,18,1))
s.groups=groups
def jobs():
    for i,d in enumerate(DESIGN,1):
        b,k,w,*_=d
        tag=f'stress{i:02d}-b{b}-k{k}-w{w}'
        q=s.params(tag,*d,'tail_stress',SEQ,5,ARMS)
        assert q['n']<=105000
        yield tag,dict(q,hook=r.PLUGIN[str(b)])
def render(q):return r.render(q)
def cases():
    for tag,x in t.cases('tail_stress',jobs,render):yield tag,x,r.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:r.report(list(cases()))
