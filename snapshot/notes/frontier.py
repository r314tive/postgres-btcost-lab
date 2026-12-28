"""Exact (rational) reference loss for a common decision with U, V or S."""
from pathlib import Path
import sys
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).parent))
import tenant
def evaluate(z,reference='cap'):
    assert all(len({tuple(sorted(x['forced'].items())) for x in q.values()})==1 for q in z.values())
    assert all(x['match'] for q in z.values() for x in q.values())
    a={k:q[reference]['forced'] for k,q in z.items()}
    minima={k:min(f.values()) for k,f in a.items()}
    ratios={k:{i:F(b,minima[k]) for i,b in row.items()} for k,row in a.items()}
    w={i:max(x[i] for x in ratios.values()) for i in a['hot']}
    j=min(w.values())
    best=tuple(i for i,v in w.items() if v==j)
    variants={}
    for v in z['hot']:
        selected=tuple(q[v]['path'] for q in z.values())
        wv=max(ratios[k][q[v]['path']] for k,q in z.items())
        if len(set(selected))==1:assert wv>=j
        variants[v]=(wv,selected)
    return w,best,j,variants
def audit(*args,**kw):
    data=[]
    for tag,rec,z in tenant.cases(*args,**kw):
        w,best,j,variants=evaluate(z)
        generic=rec['params']['mode']=='generic'
        if generic:assert all(len(set(s))==1 for wv,s in variants.values())
        data.append((tag,j,variants,generic))
        print(tag,best,*[str(x) for x in w.values()])
    for name in ['all','generic','custom']:
        cases=[q for q in data if name=='all' or q[3]==(name=='generic')]
        if not cases:continue
        print(name,len(cases),'best shared',max((j,t) for t,j,_,g in cases))
        for v in sorted(cases[0][2]):
            print(v,'max R',max((z[v][0],t) for t,j,z,g in cases),
                'max ratio to best shared',max((z[v][0]/j,t) for t,j,z,g in cases),
                'exact',sum(z[v][0]==j for t,j,z,g in cases),'mixed',sum(len(set(z[v][1]))!=1 for t,j,z,g in cases))
if __name__=='__main__':audit()
