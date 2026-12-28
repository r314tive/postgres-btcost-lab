"""Fixed challenge spanning the saturation of cross-page update counts."""
import json,sys
if __package__:
    from . import spreadtenant,tenant
else:
    import spreadtenant,tenant
NAMES=['base','cap','occupancy','locality']
FANOUT=(69,70,71,128,512)
def jobs():
    s=json.loads((tenant.ROOT/'summaries/t000388.json').read_bytes())
    for k in (2,8,16,64):
        for f in FANOUT:
            yield f'v388-{k:03d}-f{f:04d}',s['block'],dict(s['params'],mode='generic',tenants=k,fanout=f)
def render(p):
    assert p['mode']=='generic' and p['fanout'] in FANOUT
    prior=spreadtenant.FANOUT
    try:
        spreadtenant.FANOUT=FANOUT
        return spreadtenant.render(p)
    finally:
        spreadtenant.FANOUT=prior
if __name__=='__main__':
    if '--guest' in sys.argv:
        tenant.render=render
        tenant.guest_run()
    else:
        tenant.audit(NAMES,'cross-',jobs,render)
