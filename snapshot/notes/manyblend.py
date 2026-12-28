"""Evaluate the parameter mixture price on measured widecap column statistics."""
import sys
if __package__:
    from . import skew,manykeys as m
else:
    import skew,manykeys as m
NAMES=['base','center','blend']
PREFIX='manyblend-'
def jobs():
    # Preserve the first 24, add generic counterfactuals and new equal/skewed groups.
    yield from m.jobs()
    for tag,b,p in m.jobs():
        if p['mode']=='custom' and (b==32 or p['distinct'] in (4,512)):
            yield tag[:-1]+'g',b,dict(p,mode='generic')
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=m.render
        skew.guest_run(analyzer='widecap')
    else:
        skew.audit(NAMES,PREFIX,jobs,m.render)
