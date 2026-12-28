"""Client time in microseconds. A median over six histories per cell,
then sum across cells. Bootstrap whole designs, never individual calls."""
import cacheflip_hold as hold, cacheflip_test as test, cacheflip_anchor as anchor
from tid_effect import summarize
from collections import Counter
c=hold.c
def data(xs,V,mode='auto',start=0,cells=c.CELLS):
    return {row[0]:{v:sum(c.duration(row,v,a,b,mode,start)for a,b in cells)for v in V}for row in xs}
def aggregate(xs,V,mode='auto',start=0,cells=c.CELLS):
    d=data(xs,V,mode,start,cells)
    return [round(sum(w[v]for w in d.values()),2)for v in V]
def report(lib,xs):
    V=lib.NAMES
    print(lib.__name__,len(xs),V)
    for mode in c.MODES:
        print(mode,aggregate(xs,V,mode))
    print('auto suffix',aggregate(xs,V,start=10))
    print('counts',[sum(row[3][v,a,b]for row in xs for a,b in c.CELLS)for v in V])
    for v in V:
        hist=[];diff=[];times=[];bs=[];pb=[]
        for row in xs:
            t,x,z,cnt,f,tr=row
            for a in c.TAIL:
                lo,hi=[c.duration(row,v,a,b,'auto',10)for b in c.PFX]
                if cnt[v,a,'low']!=cnt[v,a,'high']:hist.append((max(lo/hi,hi/lo),t,a,lo,hi))
                for b in c.PFX:
                    times.append((c.duration(row,v,a,b,'auto')/c.duration(row,'base',a,b,'auto'),t,a,b))
                    for pos in range(1,43):
                        u=tr[v,a,b,pos];bs.append(u['b']);pb.append(u['plan_b'])
                        diff.append((tr['base',a,b,pos]['mode'],u['mode']))
        print(v,'B,plan B',sum(bs),sum(pb),'modes',Counter(diff),'prefix',len(hist),max(hist,default=None),'slowest',max(times))
    d=data(xs,V)
    for u,v in [('base',v)for v in V[1:]]+([('btvalue','btvisitvalue'),('btvisits','btvisitvalue')] if lib==hold else []):
        print(u,v,summarize(d,xs,u,v))
    if lib==hold:
        for exposed in (True,False):
            rs=[r for r in xs if (any(r[5]['base',a,b,j]['mode']!=r[5]['btvalue',a,b,j]['mode']
                    for a,b in c.CELLS for j in range(1,43)))==exposed]
            print('change',exposed,len(rs),aggregate(rs,V))
        for boot in [0,1]:
            from statistics import median
            print('boot',boot,[round(sum(median(sum(r[2][v,a,b,'auto',boot,i])for i in range(3))
                            for r in xs for a,b in c.CELLS),2)for v in V])
        for b in (8,32,'new','control'):
            rs=[r for r in xs if b in [r[1]['params']['block'],r[1]['params']['plate']]]
            print(b,aggregate(rs,V))
        for a,b in c.CELLS: print(a,b,aggregate(xs,V,cells=[(a,b)]))
        for row in xs:print(row[0],*(round(d[row[0]][v],2)for v in V))
def main():
    for lib in (anchor,test,hold):
        xs=list(lib.cases())
        if lib==hold:
            assert len({r[1]['params']['group']for r in xs[2:]})==8
            for r in xs[:2]:
                for v in lib.NAMES:
                    print('replay',r[0],v,[r[3][v,'rich',b]for b in c.PFX],
                          [round(c.duration(r,v,'rich',b,'auto',10),2)for b in c.PFX])
            xs=xs[2:]
        report(lib,xs)
if __name__=='__main__':main()
