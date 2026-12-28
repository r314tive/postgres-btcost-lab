"""Static choices among *whole* episodes of three SQL texts. Calibration only.
Regret uses measured per-class medians, not arbitrary mixing of single calls
between cached statements in the middle of an episode.
"""
from itertools import combinations
from statistics import median
import prefix_choice as c
def frontier(rows):
    # For p(native)=x,p(adaptive)=y,p(id)=1-x-y minimize the envelope
    # max_j (a_j x + b_j y + c_j) on a triangle. An optimum is a vertex,
    # an edge crossover, or an intersection of three planes.
    planes=[]
    for row in rows:
        a,b,d=[v/min(row)for v in row]
        planes.append((a-d,b-d,d))
    def diff(i,j):return tuple(x-y for x,y in zip(planes[i],planes[j]))
    def cost(p):return max(sum(w*z for w,z in zip(p,r))/min(r)for r in rows)
    def intersection(l,m):
        a,b,d=l;e,f,g=m
        det=a*f-b*e
        if abs(det)>1e-14:
            x=(b*g-d*f)/det;y=(d*e-a*g)/det
            if min(x,y,1-x-y)>=-1e-10:
                z=[max(0.,w)for w in (x,y,1-x-y)]
                return tuple(w/sum(z)for w in z)
    single=[(1,0,0),(0,1,0),(0,0,1)]
    candidates=list(single)
    for i,j in combinations(range(len(rows)),2):
        for edge in ((1,0,0),(0,1,0),(1,1,-1)):
            p=intersection(diff(i,j),edge)
            if p:candidates.append(p)
        for k in range(j+1,len(rows)):
            p=intersection(diff(i,j),diff(i,k))
            if p:candidates.append(p)
    best=min(candidates,key=cost)
    assert cost(best)<=min(map(cost,single))+1e-9
    return [cost(p)for p in single],best,cost(best)
def rows(xs,mode,jj,empty=True,v='base'):
    out=[]
    for typ in (['both','absent']if empty else ['both']):
        out+=list(c.table(xs,v,mode,typ,jj))
    return out
def run():
    xs=list(c.cases())
    assert len(xs)==16
    for mode in ('custom','generic','auto'):
        for empty in (False,True):
            d=rows(xs,mode,(0,1),empty)
            costs,p,r=frontier(d)
            _,train,_=frontier(rows(xs,mode,(0,),empty))
            second=rows(xs,mode,(1,),empty)
            val=max(sum(w*z for w,z in zip(train,x))/min(x)for x in second)
            print(mode,empty,'single',[round(w,4)for w in costs],'weights',[round(w,5)for w in p],
                  'risk',round(r,5),'check mirror',round(val,5))
    u,v=[list(map(sum,zip(*c.table(xs,'base','custom',t))))for t in ('single','heavy')]
    assert u[0]<u[2]<u[1]and v[2]<v[1]<v[0]
    print('custom mean crossover',(u[2]-u[0])/(u[2]-u[0]+v[0]-v[2]))
if __name__=='__main__':run()
