"""Fixed primary comparison hard vs trace. Paired placement challenge, no feature tuning.
Separate localization via save, clip and soft plus the fixed 64-page control."""
import sys
if __package__:from . import quota_compare as v,quota_fresh as d
else:import quota_compare as v,quota_fresh as d
s=v.s
h=v.h
t=v.t
NAMES=v.NAMES
ARMS=['auto','a','i','packed','trace','save','clip','hard','soft','hard64','soft64']
SEQ={'cold_mix':'CEXYHNU','warm_mix':'CEXYHNU','cold_absent':'CCUCNEC','warm_skew':'XEXYYUE'}
def jobs():
    for tag,q in d.jobs(SEQ,ARMS):yield tag,v.params(q,'quota_check',ARMS)
def render(q):return v.batch(q,d.fixture(q),s.args(q))
def cases():
    for tag,x in t.cases('quota_check',jobs,render):yield tag,x,v.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:v.c.report(list(cases()),ARMS)
