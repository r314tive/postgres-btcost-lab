"""Assert shape of mirrored repetitions and observations under a path switch.
Run on the collected, frozen builds. Does not select a new candidate.
"""
from pathlib import Path
import math,json,gzip
from collections import Counter
from statistics import median
import cold_repeat as s,cold_transition as tr,cold_switch as sw,cold_wide as w,cold_demo as demo,cold_cost as cost
def old(q):
    tag=q['source']
    z=json.loads(gzip.decompress((s.t.ROOT/'records'/(tag+'.json.gz')).read_bytes()))
    assert z['params']==q['p']and z['block']==q['block']
    return z
def phys(o):
    return [{k:t for k,t in r.items()if k!='relfilenode'}for r in o['physical']]
def stats(c):
    return [c[k]for k in ('upd','dead','hot','del','live','horizon')]
def repeat(xs):
    assert len(xs)==12
    first=Counter()
    for tag,x,z,m in xs:
        q=x['params'];p=q['p'];o=old(q)
        assert o['setup']==x['setup']and phys(x)==o['physical']
        a=q['source']=='t002643'
        first[q['source'],q['order'][0],q['flip']]+=1
        for i,v in enumerate(q['order']):
            u=m[i,'start'];r=m[i,'end']
            assert stats(u)==stats(r)==([500,500,0,0,156,0]if a else[4398,7898,0,3500,102,1])
            for arm in s.ARMS:
                for key in ('hot','cold'):
                    docs=z[i,arm,key,'plan']
                    assert len(docs)==8 and len(z[i,arm,key,'wire'])==31
                    assert len({y[:3]for y in docs[1:]})==1
                    if arm!='seq':
                        k=key+('' if arm=='native'else '_force_'+arm)
                        assert docs[1][:2]==s.t.metric(o['plans'][v][k])[:2]
            count=88*(1+int(v=='base'))
            extra=(500 if i==0 else 0)if a else (count//2)*4398
            du=[b-c for b,c in zip(r['idx']['acct_u'],u['idx']['acct_u'])]
            dv=[b-c for b,c in zip(r['idx']['acct_ver'],u['idx']['acct_ver'])]
            assert du==[count,count+extra,count if a else 0]
            cnt=88*(1+int(not a and v!='base'))
            assert dv==[2*cnt,cnt,cnt if a else 0]
    assert len(first)==12 and set(first.values())=={1}
def wide(xs):
    assert len(xs)==5
    for tag,x,z,ref in xs:
        delta=[(r['relname'],k,r[k],u[k])for r,u in zip(x['physical'],ref['physical'],strict=True)for k in u if r[k]!=u[k]]
        assert delta==([('t','relallvisible',3797,3789)]if tag=='t002650'else[])
        assert {(r['attname'],k)for r,u in zip(x['stats'],ref['stats'],strict=True)
             for k in ('avg_width','correlation','n_distinct')if r[k]!=u[k]}=={(k,'correlation')for k in ('id','b','c')}
        for j,v in enumerate(x['params']['order']):
            for k in ('prefix','full','any1'):
                assert len(z[j,k,'wire'])==13
                seq=z[j,k,'plan']
                assert len(seq)==3 and seq[1][:2]==seq[2][:2]==s.t.metric(ref['plans'][v][k])[:2]
def controls():
    a=list(tr.cases());b=list(sw.cases())
    assert len(a)==8 and len(b)==16
    for tag,x,obs,cat,cc in a+b:
        q=x['params']
        assert len(cat)==4 and all(z==cat[0]for z in cat)
        assert len(cc)==20 and len(obs)==18
        assert len({tuple(stats(c)[:5])for c in cc})==1
        small=q['source']=='t002643'
        count=501 if small else 4399
        if 'plain'in q:
            affected=bool(q['release']and q['plain'])
            rows=[r for r in obs if r['key']=='hot' and r['phase']==2]
            prices=[r['b']for r in rows]
            assert prices==([21,8,8]if small else[160,50,50])if affected else prices==([16]*3 if small else[113]*3)
            assert [r['u'][1]for r in rows]==[count]+[1 if affected else count]*2
            assert rows[-1]['cost']==next(r['cost']for r in obs if r['phase']==0 and r['key']=='hot')
        else:
            rows=[r for r in obs if r['arm']=='u'and r['key']=='hot']
            if small and q['release']:
                assert [r['u'][1]for r in rows]==[501,501,501,1,1,1]
                assert [r['b']for r in rows]==[16,16,22,8,8,8]
            else:assert all(r['u'][1]==count for r in rows)
    d=list(demo.cases())
    assert len(d)==2
    for v,z in d:
        assert [r[1]for r in z]==[1,1,0,0,0,0,0]
        assert [r[3]for r in z]==[113,113,114,113,160,50,50]
        assert [r[4]for r in z]==[4399]*5+[1,1]
        assert [r[5]for r in z]==[7898]*7
def mirror(xs):
    for src in ('t002643','t002654'):
        pool=[r for r in xs if r[0].startswith(src)]
        for k in ('hot','cold'):
            for v in s.NAMES:
                a=[(i,median(z[i,'native',k,'wire']))for tag,x,z,m in pool for i,g in enumerate(x['params']['order'])if v==g]
                print(src,k,v,'time',round(median(t for i,t in a),3),'halves',
                      [round(median(t for i,t in a if i//3==h),3) for h in (0,1)])
            def clock(v):
                return [median(median(z[i,'native',k,'wire'])for i,g in enumerate(x['params']['order'])if v==g)for tag,x,z,m in pool]
            ratios=[a/b for a,b in zip(clock('btmiss'),clock('base'))]
            print('by load BTMISS/BASE',round(median(ratios),4),sum(r<1 for r in ratios),'of six')
def hot(xs):
    for tag,x,z,ref in xs:
        for k in ('prefix','full','any1'):
            def latency(v):
                return median(y for j,g in enumerate(x['params']['order'])if g==v for y in z[j,k,'wire'])
            times=list(map(latency,s.NAMES))
            print(tag,k,*(round(a,2)for a in times),'speedup',round(times[0]/times[2],3))
if __name__=='__main__':
    xs=list(s.cases());ys=list(w.cases());cs=list(cost.cases())
    repeat(xs);wide(ys);controls();assert len(cs)==20
    mirror(xs);hot(ys);cost.report(cs)
    print('OK 5324 EXPLAIN and 22736 libpq calls, 19446 after warmup')
