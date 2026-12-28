"""Check discrete phases, operation counts and both prices against PG."""
from statistics import median
from collections import Counter
if __package__:from . import stride_plan as s,stride_bound as b,first_audit as a,stride_test as tst
else:import stride_plan as s,stride_bound as b,first_audit as a,stride_test as tst

def route(K,G,L,r,t):
    Q=(K*G-2)//L
    j=0;g=-1;seek=True;check=False
    pages=[];S=V=0
    while True:
        V+=1;S+=seek
        if j==Q:return pages,S,V
        u,v=divmod((j+1)*L,G)
        z=v*K+u-r*K-t
        if check and (u<g or u==g and (v==0 or z<0)):
            h=g;seek=True;check=False
        else:
            if not seek:pages.append(j)
            h=u+int(v>0 and z>0)
            equal=v>0 and z==0
            seek=seek and v>0 and not equal and h-g<=3
            check=not seek and not equal
        dest=min(Q,(h*G+r-int(h>t and r>0))//L)if seek else j+1
        assert j<dest
        g=h;j=dest

def regular(xs):
    n=nfast=0
    for tag,x,z in xs:
        q=x['params'];L=q['L'];K=q['actual'];G=q['per']
        assert all(u[4]==L for u in x['aux']['leaves'][:-1])
        for k,r in enumerate(q['ranks'],1):
            t=k-1
            assert k+q['offsets'][t]==1+r*K+t
            pages,S,V=route(K,G,L,r,t)
            assert pages==list(b.forced(G,K,L,r*K+t))
            u=z['btmeter',k,'i'][0]
            m=u.get('meter',[])
            obs=(m[17],u['search'],m[5],u['b'])if m else (u['forced2'],u['search'],u['pages'],u['b'])
            assert obs==(len(pages)*L,S,V,1+S+V),(tag,k,obs,S,V)
            if m:
                f,x1,p0,p1,x2,*rest=b.key(G,K,L,r*K+t)
                assert (f,x1,x2)==(m[17],*z['btfirstmeter',k,'i'][0]['meter'][3:5])
                nfast+=1
            n+=1
    print('exact F S V B',n,'old fast counts',nfast)
def prices(xs):
    counts=Counter()
    for tag,x,z in xs:
        q=x['params'];leaves=x['aux']['leaves']
        pivots=[(u,y or None)for u,y,*_ in leaves[1:]]
        fraction=sum(y[0]-x1[0]>1 for x1,y in zip(pivots,pivots[1:]))/(len(pivots)-1)
        if q['stage']=='stride_mixed':assert 0<fraction<1
        else:assert fraction==1
        prior=q['n']*(.02855 if q['block']==8 else .00914)+4.0125
        for k,off in enumerate(q['offsets'],1):
            base=z['base',k,'i'][0]['cost']
            assert base==z['btphaseboth',k,'i'][0]['cost']
            pure=prior if fraction==1 else base
            target=s.p.ID+43*(off+k)
            pages,S,V=a.route(pivots,target,False)
            phase=a.price((pages,S,V),q,len(leaves),True)
            blend=fraction*prior+(1-fraction)*phase
            for v,value in [('btstrideprice',pure),('btstrideblend',blend)]:
                assert abs(value-z[v,k,'i'][0]['cost'])<.0051,(tag,k,v,value,z[v,k,'i'][0]['cost'])
                if z['base',k,'native'][0]['path']!=z[v,k,'native'][0]['path']:
                    counts[q['stage'],q['block'],v]+=1
    print('choice changes',counts)
def paired(xs):
    groups={}
    for tag,x,z in xs:
        q=x['params']
        if q['stage']!='stride_mixed':continue
        groups.setdefault((q['profile'],q['block']),{})[q['layout']]=z
    top=[]
    for group,data in groups.items():
        zm=data['mix'];zc=data['cluster']
        for k in range(1,9):
            def get(z,v,arm,attr):return median(u[attr] for u in z[v,k,arm])
            assert all(get(zm,'btmeter','i',a)==get(zc,'btmeter','i',a) for a in ('search','forced2','pages','b'))
            assert all(get(zm,v,'i','cost')==get(zc,v,'i','cost') for v in tst.BINS)
            def vals(z):
                return tuple(get(z,'btstride',a,'us')for a in ('a','ba','i'))+tuple(z[v,k,'native'][0]['path']for v in ('base','btstrideblend'))
            a=vals(zm);b=vals(zc)
            score=min(min(a[:2])/a[2],b[2]/min(b[:2]))
            top.append((score,group,k,a,b,get(zm,'btmeter','i','forced2')))
    print('opposite optimal A-or-BA vs I',sum(r[0]>1 for r in top),len(top),'witnesses',sorted(top,reverse=True)[:3])
if __name__=='__main__':
    regular(list(s.cases()))
    xs=list(tst.cases())
    regular([r for r in xs if r[1]['params']['stage']=='short'])
    prices(xs)
    paired(xs)
