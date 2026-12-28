"""Re-evaluate pairwise and robust objectives from the paired C-build reruns."""
from fractions import Fraction as F
import skew,rank,clean
names=['base','locality','suffix','center']
obs=[]
for tag,x,z in skew.cases(names,'suffix-'):
    for k,q in z.items():
        assert all(y['match'] for y in q.values())
        assert len({min(y['forced'].values()) for y in q.values()})==1
        obs.append((tag,k,q))
    for k in ('prefix','residual','full'):
        if x['params']['mode']!='generic':continue
        for v in names:
            pair=[z[k+'_'+key][v] for key in ('common','rare')]
            assert pair[0]['path']==pair[1]['path']
            bound=min(max(F(y['forced'][i],min(y['forced'].values())) for y in pair) for i in pair[0]['forced'])
            assert bound<=max(y['regret'] for y in pair)
            if tag in ('b8-w1090-g-k128-r1','b32-w1090-g-k128-r1') and v=='center':
                print(tag,k,'observed minimax',bound,'actual',max(y['regret'] for y in pair))
                assert bound==max(y['regret'] for y in pair)
assert len(obs)==144
for v,ref in zip(names,[(1017,205420,72,0,0),(F(14368,17),224810,87,36,35),(F(849,10),110249,95,40,19),(F(117,5),86756,97,45,22)]):
    out=(max(q[v]['regret'] for t,k,q in obs),sum(q[v]['b'] for t,k,q in obs),
         sum(q[v]['regret']==1 for t,k,q in obs),sum(q[v]['b']<q['base']['b'] for t,k,q in obs),
         sum(q[v]['b']>q['base']['b'] for t,k,q in obs))
    print(v,out)
    assert out==ref
def data(m):return {tag:z for tag,x,z in skew.cases(m.NAMES,m.PREFIX,m.jobs,m.render)}
c,r=data(clean),data(rank)
for tag,y in r.items():
    if '-g-' not in tag or not tag.startswith('b8-'):continue
    for v in rank.NAMES:
        a,b=c[tag]['residual_rare'][v],y['residual_rare'][v]
        pages=5000 if '1090' in tag else 5174
        assert (a['b'],b['b'])==(pages,5) and a['regret']==F(pages,5)
        assert b['regret']==1 and a['path']=='seq' and b['path']=='t_a'
print('OK: 144 rerun queries, 8 generic rank contrasts')
