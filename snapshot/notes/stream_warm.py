"""Repeat after priming both native scans with the first parameter."""
import sys
if __package__:
    from . import stream_test as s
else:
    import stream_test as s
jobs=s.jobs
def render(q):
    load,probe,labels=s.render(q)
    lines=probe.splitlines()
    assert labels[0]==['bulk',0,0] and labels[len(s.STEPS)]==['bulk',-1,0]
    priming=[lines[i+1][:-1]+r' \g /dev/null' for i in (0,len(s.STEPS))]
    return load,'\n'.join(lines[:1]+priming+lines[1:])+'\n',labels
if __name__=='__main__':
    if '--guest' in sys.argv:s.t.guest(jobs,render)
    else:s.audit('stream_warm',render,True)
