"""Separate EXPLAIN sessions for the sham (non-skip) control."""
import sys
if __package__:from . import jointleaf_other as s
else:import jointleaf_other as s
NAMES=s.NAMES
jobs=s.jobs
render=s.explain
def cases():
    for tag,x in s.t.cases('jointleaf_otherplans',jobs,render):
        s.check_plans(x)
        yield tag,x
if __name__=='__main__':
    if '--guest'in sys.argv:s.t.guest(jobs,render)
    else:print(len(list(cases())))
