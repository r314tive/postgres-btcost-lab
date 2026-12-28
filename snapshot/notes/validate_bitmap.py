"""Frozen solver vs two real series. Index work is a separate measured input."""
from collections import Counter
if __package__:
    from . import bitmap_model as sim, tbm_curve as curve
else:
    import bitmap_model as sim, tbm_curve as curve
p,d=curve.p,curve.d
def validate(name,series):
    refs={tag:(x,z)for tag,x,z in p.loss.bl.cases()} if name=='policy'else {}
    counts=Counter()
    for tag,x,z in series:
        cfg=x['params'];b=cfg['block']
        pagecount=next(r['relpages']for r in x['physical']if r['relname']=='t')
        perpage=[{8:6,32:24}[b]]*pagecount
        tids=(refs[tag][0]if refs else x)['aux']['tids']
        groups={key for v,m,key,arm in z}
        for key,a,i,n in d._arguments(3600):
            if key not in groups:continue
            ss=p.loss.sets(tids,a,i)
            streams=dict(a=sorted(q for q,o,t,g,j in tids if g==a),
                         i=[q for _,q,o in sorted((t,q,o)for q,o,t,g,j in tids if j==i)])
            if refs:
                # Single-index bitmap work on separate unpatched reload
                idx={h:refs[tag][1]['base',16384,key,'b'+h]['ix'][0][0]for h in 'ai'}
            else:
                # One held-fixed pair of index prices from the all-exact control
                idx=dict(zip('ai',[j[0]for j in z['base',16384,key,'ai']['ix']],strict=True))
            for v,m in sorted({(v,m)for v,m,k,arm in z if k==key}):
                masks={h:sim.loss(s,b,m,v) for h,s in streams.items()}
                for arm in ('ai','ia'):
                    pred=p.loss.prediction(ss,masks,perpage,arm,idx)
                    r=z[v,m,key,arm]
                    seen=tuple(r[h]for h in ('b','exact','lossy','recheck','n'))+tuple(arm[0]for arm in r['ix'])
                    assert pred==seen,(tag,v,m,key,arm,pred,seen)
                    counts[v]+=1
    print(name,sum(counts.values()),dict(counts))
if __name__=='__main__':
    validate('policy',p.cases())
    validate('curve',curve.cases())
