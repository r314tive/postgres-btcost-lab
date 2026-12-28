"""Per-input heap estimates and their exact/partial intersection."""
from math import isclose,ceil
import inspect,sys,random
if __package__:
    from . import run_probe as p
else:
    import run_probe as p
t,c,h=p.t,p.c,p.h
NAMES=['bmcover','bmrange','bmsure']
def jobs():
    for tag,q in p.jobs():
        vs=NAMES[:];random.Random(tag+'heap').shuffle(vs)
        yield tag,dict(q,order=vs)
def render(q):return p.render(q)
def guest(j,r,aux=None):
    src=inspect.getsource(h.pt.guest)
    target="            elif cur is not None and 'labpeek ' in line:"
    assert src.count(target)==1
    src=src.replace(target,"""            elif cur is not None and 'lablimits ' in line:
                diag[cur].append(line.split('lablimits ',1)[1].split())
            elif cur is not None and 'labheap ' in line:
                diag[cur].append(line.split('labheap ',1)[1].split())
            elif cur is not None and 'labruns ' in line:
                diag[cur].append(line.split('labruns ',1)[1].split())
            elif cur is not None and 'labjoint ' in line:
                diag[cur].append(line.split('labjoint ',1)[1].split())
"""+target).replace("env['guest'](j,r)","env['guest'](j,r,aux)")
    env=dict(vars(h.pt),aux=aux);exec(src,env)
    env['guest'](j,r)
def validate(d,m,block):
    a,seen,ov,hits,mp,N,T,na,nb,C,ha,hb,E,hj,K,H,cpu,V=d
    assert C==m*1024//{8:64,32:176}[block]
    assert 0<=mp<=hits and mp<=ov<=seen and 1<=ha<=T and 1<=hb<=T
    assert isclose(hj,min(ha,hb,mp*E/hits if hits else E))
    assert isclose(K,min(ha,hb,max(hj,ov,ha+hb-T,hb*(ov+ha/T)/(seen+1))))
    pa,pb=[(1-C/(2*f)) if f>C else 0 for f in (ha,hb)]
    assert isclose(H,hj+(K-hj)*(1-(1-pa)*(1-pb)))
    u=(1-pa)*(1-pb)*E
    if a:u+=K*(pa*N/T+(1-pa)*pb*na/ha)
    else:u+=K*(pb*N/T+(1-pb)*pa*nb/hb)
    assert isclose(cpu,u)
    assert V==max(1,round(max(E,min(N,cpu))))
def summary(x):
    obs=c.summary(x)
    for part in x['parts']:
        v=part['v']
        for (m,arm,k,i,n),doc,log in zip(x['labels'],part['plans'],part['diag'],strict=True):
            point=obs[v,m,k,arm]
            data=[list(map(float,row))for row in log]
            assert all(len(l)in (6,7,9,14,18)for l in data)
            traces=[l for l in data if len(l)==14]
            joint=[l for l in data if len(l)==6]
            runs=[l for l in data if len(l)==9]
            cover=[l for l in data if len(l)==18]
            limits=[l for l in data if len(l)==7]
            assert not data or arm!='generic'
            for d in cover:validate(d,m,x['params']['block'])
            assert len(limits)==(len(joint) if v=='bmfrechet' else 0)
            for idx,(u,w,both,shorter,prior,result) in enumerate(joint):
                post=result
                if limits:
                    sa,si,ind,N,common,post,final=limits[idx]
                    assert common==both and prior==ind and result==final
                    assert isclose(result,min(sa,si,max(0,sa+si-1,common/N,post)))
                    assert isclose(ind,sa*si)
                assert 0<=both<=min(u,w) and 0<=post<=prior<=shorter<=1
                assert any(isclose(post,min(prior,(both*shorter+prior)/(r+1)),rel_tol=1e-12)for r in (u,w)if r>0)
            for slot,bitmap,size,R,A,Q,T,H,J in runs:
                assert 0<=A<R<=size<=Q and size>=2 and 0<=J<=H
                linear=v in ('bmcover','bmrun','bmdual')
                count=R*Q/size if linear else R+Q-size
                if bitmap or not slot:count=min(count,T)
                assert isclose(count,H)
                assert isclose(J,(count-1)*A/max(1,R-1) if linear else min(A,max(0,count-1)))
            if i:assert data==point['data'],(x['params']['tag'],m,k,arm,v)
            point.update(tag=x['params']['tag'],k=k,m=m,v=v,arm=arm,data=data,trace=traces,joint=joint,runs=runs,cover=cover,limits=limits,suite=x['params']['suite'])
    return obs
def cases():
    before={tag:(x,z)for tag,x,z in p.cases()}
    for tag,x in t.cases('run_heap',jobs,render):
        z=summary(x)
        p.merge(x,z,before[tag])
        z.update(before[tag][1])
        yield tag,x,z
def report(xs):
    names=['bmshrink',*NAMES]
    p.table(xs,names=names)
    for group in (('pair','suffix'),('layout',),('even','skew','hide'),('drift','swap','repeat','plus'),('fresh','stale')):
        p.table(xs,group[0],lambda r:r['suite']in group,names)
    p.changes(xs,'bmsure')
if __name__=='__main__':
    if '--guest'in sys.argv:guest(jobs,render)
    else:report(list(cases()))
