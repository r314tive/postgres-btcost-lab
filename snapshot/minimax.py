"""Exact finite decision problem for two forced index families on generic probes."""
from pathlib import Path
from fractions import Fraction as F
import gzip, json, sys, itertools
R=Path(__file__).resolve().parent
def shape(node):
    keys=('Node Type','Index Name','Index Cond','Filter','Recheck Cond',
          'Plan Rows','Total Cost','Startup Cost','Scan Direction')
    return tuple(node.get(k) for k in keys),tuple(map(shape,node.get('Plans',[])))
def accesses(plan):
    return sum(plan.get(a+' '+b+' Blocks',0) for a,b in itertools.product(('Shared','Local'),('Hit','Read')))
def game(uid):
    r=json.loads(gzip.decompress((R/'records'/(uid+'.json.gz')).read_bytes()))
    assert r['params']['family']=='versions' and r['params']['mode']=='generic'
    matrix={}
    for v,z in r['plans'].items():
        for suffix in ('','_force_u','_force_ver'):
            a,b=(z[k+suffix]['Plan'] for k in ('hot','cold'))
            assert shape(a)==shape(b),(uid,v,suffix)
            if suffix:
                assert ('acct_'+suffix[7:]) in str(shape(a))
                result=accesses(a),accesses(b)
                assert matrix.setdefault(suffix[7:],result)==result,(uid,v,suffix)
    u,w=matrix['u'],matrix['ver']
    best=tuple(map(min,u,w))
    a,b=[F(v,l) for v,l in zip(u,best)]
    c,d=[F(v,l) for v,l in zip(w,best)]
    # probability p of selecting u. The upper envelope of two affine
    # functions can attain its minimum only at a vertex or on a flat segment.
    def loss(p):return max(c+(a-c)*p,d+(b-d)*p)
    points=[F(0),F(1)]
    if a-c!=b-d:
        p=F(d-c,a-c-b+d)
        if 0<p<1:points.append(p)
    pure=min(loss(p) for p in points[:2])
    mixed,weight=min((loss(p),p) for p in points)
    slope=(u[0]-w[0])-(u[1]-w[1])
    crossover=F(w[1]-u[1],slope) if slope else None
    return dict(block=r['block'],u=u,ver=w,minimax=pure,mixed=mixed,weight_u=weight,hot_boundary=crossover)
if __name__=='__main__':
    for uid in sys.argv[1:] or ('t000019','t000021'):
        print(uid, *(f'{k}={v}' for k,v in game(uid).items()))
