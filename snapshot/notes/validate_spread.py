"""Audit the recurrence tests and the local objectives for the new families."""
from collections import Counter
import math,statistics
from fractions import Fraction as F
import statsbench,mixbench,manykeys,manycap,manyhedge
def repeats():
    s={t:g for t,p,g in statsbench.cases()}
    m={t:g for t,p,g in mixbench.cases()}
    assert sum(len(y) for d in s.values() for y in d.values())==530
    assert sum(len(y) for d in m.values() for y in d.values())==560
    def check(series,key,v,want):
        hist=Counter(y['b'] for y in series[key][v])
        assert hist==want,(key,v,hist)
    check(s,'third','base',{3855:24})
    for v in ('heavy','wideall','widecap'):check(s,'third',v,{50:24})
    check(s,'half','heavy',{50:13,1797:11})
    assert all((y['s']['top4'][0]>=.5)==(y['b']==50) for y in s['half']['heavy'])
    check(s,'order1','heavy',{183:4})
    check(s,'order2','heavy',{14:4})
    check(s,'pair109','twoval',{50:6})
    check(s,'pair110','twoval',{1795:6})
    check(m,'thin','widecap',{50:5,3855:11})
    check(m,'oversize','widecap',{50:6,3855:10})
    for v in ('mixcap','reuse','bytecap'):
        for t in ('thin','oversize'):check(m,t,v,{50:16})
    check(m,'sixteen','mixcap',{50:9,1810:7})
    check(m,'sixteen','reuse',{50:4,1810:12})
    check(m,'sixteen','bytecap',{50:16})
    for v in ('base','bytecap'):
        for r in m['sixteen'][v]:assert r['a']['mcv_index']==16
    for v in ('mixcap','reuse'):
        for r in m['sixteen'][v]:
            assert (r['s']['n_distinct']==2)==(r['a']['mcv_index'] is None)==(r['b']==1810)
    for t,expected in [('random',411688),('packed',6383)]:
        for v in ('heavy','wideall'):
            for r in s[t][v]:
                a=r['a']
                assert (a['mcv'],a['hist'],a['stored'])==(100,101,expected)
    for r in m['random']['bytecap']:
        assert (r['a']['mbytes'],r['a']['hbytes'],r['a']['stored'])==(32768,32768,65576)
    for t,g in m.items():
        print('median us',t,[(v,statistics.median(r['us'] for r in rr)) for v,rr in g.items()])
def summary(rows,names):
    print('queries',len(rows))
    for j,v in enumerate(names):
        rmax=max((q[j]['regret'],t,k) for t,k,q in rows)
        print(v,rmax,sum(q[j]['b'] for t,k,q in rows),sum(q[j]['regret']==1 for t,k,q in rows),
              [sum(((q[j]['b']>q[0]['b'])-(q[j]['b']<q[0]['b']))==i for t,k,q in rows) for i in [-1,0,1]])
def many():
    rows=[]
    for tag,x,z,y,w in manycap.cases():
        for k,q in z.items():
            joint=[w[k]['base'],w[k]['locality'],w[k]['center'],q['base'],q['center']]
            assert len({min(v['forced'].values()) for v in joint})==1
            rows.append((tag,k,joint))
    assert len(rows)==144
    summary(rows,['base','locality','center','widecap+base','widecap+center'])
def projected():
    names=manyhedge.NAMES
    checks=0
    universe=list(manyhedge.cases())
    assert len(universe)==52
    for tag,x,z in universe:
        if x['params']['mode']!='generic':
            for q in z.values():assert q['center']['b']==q['blend']['b']==q['hedge']['b']
            continue
        p=x['params']
        D=p['distinct']
        n=p['n']
        a=next(j for j in x['stats'] if j['attname']=='a')
        fs=a['most_common_freqs'] or []
        size=sum(y*y for y in fs)
        if D>len(fs):size+=(1-sum(fs))**2/(D-len(fs))
        mean=n/D
        target=n*math.sqrt(size/D)
        hedge=max(mean,min(math.sqrt(n),target))
        assert max(hedge,n/hedge)<=max(mean,n/mean)+1e-8
        for kind in ('prefix','residual','full'):
            for v in names:
                pair=[z[kind+'_'+q][v] for q in ('common','rare')]
                assert pair[0]['path']==pair[1]['path']
                floor=min(max(F(y['forced'][i],min(y['forced'].values())) for y in pair) for i in pair[0]['forced'])
                assert floor<=max(y['regret'] for y in pair)
                checks+=1
                if kind=='prefix' and v=='hedge' and tag in ('b8-d3000-skew-g','b8-d0512-skew-g'):
                    print(tag,mean,target,hedge,'minimax',floor,'actual',max(y['regret'] for y in pair))
    for new in (False,True):
        rows=[(t,k,[q[v] for v in names]) for t,x,z in universe if t.startswith('new-')==new for k,q in z.items()]
        summary(rows,names)
    print(checks,'generic paired paths checked')
if __name__=='__main__':
    repeats()
    many()
    projected()
