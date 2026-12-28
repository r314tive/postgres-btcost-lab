"""Observe a bounded forward or two-ended physical B-tree descent."""
import sys,random,inspect
from math import isclose
from collections import Counter
if __package__:
    from . import edge_swap as e
else:
    import edge_swap as e
h,t,c,p=e.h,e.t,e.c,e.p
NAMES=['bmleaf','bmends','bmagree']
def jobs():
    for tag,q in e.design():
        vs=NAMES[:];random.Random('two'+tag).shuffle(vs)
        yield tag,dict(q,order=vs)
def render(q):return e.render(q)
def guest(j,r,aux=None):
    src=inspect.getsource(h.h.pt.guest)
    target="            elif cur is not None and 'labpeek ' in line:"
    assert src.count(target)==1
    src=src.replace(target,"""            elif cur is not None and 'labfence ' in line:
                diag[cur].append(line.split('labfence ',1)[1].split())
            elif cur is not None and 'labspan ' in line:
                diag[cur].append(line.split('labspan ',1)[1].split())
            elif cur is not None and 'labedge ' in line:
                diag[cur].append(line.split('labedge ',1)[1].split())
            elif cur is not None and 'labmerge ' in line:
                diag[cur].append(line.split('labmerge ',1)[1].split())
            elif cur is not None and 'labjoint ' in line:
                diag[cur].append(line.split('labjoint ',1)[1].split())
"""+target).replace("env['guest'](j,r)","env['guest'](j,r,aux)")
    env=dict(vars(h.h.pt),aux=aux);exec(src,env)
    env['guest'](j,r)
def summary(x):
    obs=c.summary(x)
    for part in x['parts']:
        v=part['v']
        for (m,arm,k,rep,n),doc,log in zip(x['labels'],part['plans'],part['diag'],strict=True):
            point=obs[v,m,k,arm]
            data=[list(map(float,row))for row in log]
            assert all(len(l)in (6,8,9,10,12,14) for l in data)
            traces=[l for l in data if len(l)==14]
            joint=[l for l in data if len(l)==6]
            edges=[l for l in data if len(l)==12]
            spans=[l for l in data if len(l)==9]
            fences=[l for l in data if len(l)==10]
            at=0
            while at<len(fences):
                from statistics import median
                from math import ceil
                cnt=int(fences[at][2])
                rows=fences[at:at+cnt]
                assert 3<=cnt<=17 and len(rows)==cnt
                rates=[(b[5]-a[5])/(b[3]-a[3])for a,b in zip(rows,rows[1:])]
                for pos,(col,i,num,rank,gaps,block,off,med,pages,runs) in enumerate(rows):
                    assert col==0 and i==pos and num==cnt and rank==1+pos*(gaps-1)//(cnt-1)
                    assert med==median(rates) and pages==max(runs,1+ceil(med*(gaps+1)))
                at+=cnt
            for first,last,visits,adj,gap,rpc,seq,pages,fee in spans:
                assert 0<=adj<visits and 1<=pages<=last-first+1
                assert pages==visits+gap
                assert isclose(fee,(visits-adj)*rpc+adj*seq+(gap//2)*max(rpc,2*seq)+gap%2*seq)
            merges=[l for l in data if len(l)==8]
            assert not data or arm!='generic'
            for col,left,right,b,i,d,j,f,k1,g,o,budget in edges:
                assert left>=1 and right>=1 and (b,i)<=(d,j)<(f,k1)<=(g,o)
                assert 0<=budget<16
                assert any(q[7]==col and q[1]==left and not q[3]for q in traces)
            if v in ('bmends','bmagree'):
                expected=[]
                for i,j,b,l,r,a,sa,si in merges:
                    assert 0<=b<=min(i,j) and 0<=a<=min(l,r)
                    if v=='bmagree' and (l or r) and ((a==0)!=(b==0)):continue
                    i+=l;j+=r;b+=a
                    if sa<=si and i>0 or j==0:s,den=sa,i
                    else:s,den=si,j
                    prior=sa*si
                    post=max(sa+si-1,min(prior,(b*s+prior)/(den+1)))
                    expected.append([i,j,b,s,prior,post])
                assert len(joint)==len(expected)
                assert all(isclose(a,b) for u,w in zip(joint,expected)for a,b in zip(u,w))
            if rep:assert data==point['data'],(x['params']['tag'],v,m,arm,k)
            point.update(tag=x['params']['tag'],k=k,m=m,v=v,arm=arm,data=data,trace=traces,joint=joint,edges=edges,spans=spans,merges=merges,fences=fences,suite=x['params']['suite'])
    return obs
def cases():
    before=e.controls()
    for tag,x in t.cases('edge_replay',jobs,render):
        yield tag,x,e.merge(tag,x,summary(x),before[tag],False)
def report(xs):
    e.report(xs,NAMES)
    for v in NAMES:
        rows=[r for tag,x,z in xs for (w,m,k,a),r in z.items()if w==v and a=='native']
        print(v,Counter(len(q['trace'])for q in rows),Counter(len(q['edges'])for q in rows),
              Counter(q['plan_b']for q in rows))
    p.changes(xs,'bmends','bmleaf')
if __name__=='__main__':
    if '--guest'in sys.argv:guest(jobs,render)
    else:report(list(cases()))
