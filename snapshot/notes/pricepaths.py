"""Independent forced t_a, t_x, t_u, t_by_id and scan controls for the same cache fixtures."""
if __package__:
    from . import cache_all as a
else:
    import cache_all as a
f=a.c.f
NAMES=a.NAMES
PREFIX='pricepaths-'
def jobs():
    for tag,p in a.jobs():yield tag,p['block'],p['setting']
def cases():yield from f.skew.cases(NAMES,PREFIX,jobs,f.render)
if __name__=='__main__':f.skew.audit(NAMES,PREFIX,jobs,f.render)
