"""Verify direct paths against SQL controls and report loss for the new trials."""
from fractions import Fraction
if __package__:
    from . import duel,meter
else:
    import duel,meter
def main():
    m=list(meter.cases())
    assert len(m)==28
    for a,f in (('half',.5),('meter',1),('twice',2)):
        print('max work above budget',a,max(q[a]['work']-int(x['aux']['cut']*f) for tag,x,z in m for q in z.values()))
    ds=list(duel.cases())
    assert len(ds)==32
    assert all(z['null']['budget']==0 for _,_,z in ds)
    obs=[(tag,k,q) for tag,x,z in ds for k,q in z.items() if k!='null']
    assert len(obs)==384
    assert all(q['key']==q['single'] and q['id']==q['alternate'] for _,_,q in obs)
    print('minima',sum(min(q['single'],q['alternate']) for _,_,q in obs))
    for a in ('unit','four','budget','meter','generic','custom'):
        ys=[(Fraction(q[a],min(q['id'],q['key'])),tag,k,q[a]) for tag,k,q in obs]
        print(a,sum(y[-1] for y in ys),max(ys),'R>2',sum(y[0]>2 for y in ys),'R>3',sum(y[0]>3 for y in ys))
    for tag,k,q in obs:
        if (tag,k) in [('b8-w1000-k180-other','g7'),('b32-w320-k30-stale-v1','wrong'),
                       ('b8-w48-k1-absent','absent'),('b8-w48-k1-fresh-v1-dup','g5')]:
            print(tag,k,q)
if __name__=='__main__':main()
