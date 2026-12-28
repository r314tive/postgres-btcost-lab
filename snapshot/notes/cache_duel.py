"""Same table, same number of missing pages, same sampler results. Opposite overlap."""
from collections import defaultdict
import random,sys
if __package__:
    from . import cache_core as c
else:import cache_core as c
NAMES=c.NAMES
PAIRS={1:('i',250),3:('a',750),8:('i',100),10:('a',350)}
def jobs():
    for tag,q in c.jobs():
        key,count=PAIRS[q['case']]
        yield tag,dict(q,suite='duel',path=key,missing=count,arms=['native','transfer','gate','sham'],reps=11)
def render(q):
    args=c.h.d.keys(q);cmd,n=args['empty']
    lines=c.preface(q)+[c.key_masks(cmd)]
    labels=[['map']]
    count=q['missing'];key=q['path']
    lines+=[rf"""
WITH flags AS (SELECT j, substr(:'{key}',j,1) AS hit, substr(:'fixed',j,1) AS protect
      FROM generate_series(1,:nt)j),
r AS (SELECT *,row_number() OVER (ORDER BY protect,hit,hashint4(j),j) AS lo,
      row_number() OVER (ORDER BY protect,hit DESC,hashint4(j),j) AS hi FROM flags)
SELECT string_agg((lo>{count})::int::text,'' ORDER BY j) AS outside,
       string_agg((hi>{count})::int::text,'' ORDER BY j) AS inside
FROM r \gset
SELECT json_build_array(json_build_object('Plan',json_build_object('inside',:'inside','outside',:'outside')));
"""]
    labels.append(['states'])
    rng=random.Random(q['tag']+'duel')
    for rep in range(-1,q['reps']):
        seq=[(state,a)for a in q['arms']for state in ['inside','outside']]
        rng.shuffle(seq)
        for state,a in seq:
            lines+=[c.reset('index').replace(":'zero'",":'"+state+"'"),"SET LOCAL lab.seed=17;",
                    f"SET LOCAL lab.path={c.MODES[a]};"]
            for j in range(3):
                lines+=[c.s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
                labels.append([state,a,rep,j,n])
            lines+=['SET LOCAL lab.path=0;']
            if a in ('gate','sham'):
                lines+=["SELECT json_build_array(json_build_object('Plan',lab_sample()::json));"]
                labels.append([state,a,rep,'sample',n])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return c.fixture(q,c.h.d.fixture(q)),'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in c.t.cases('cache_duel',jobs,render):
        q=x['params'];m=q['missing'];p=q['path']
        plans=x['parts'][0]['plans']
        d=plans[0]['Plan'];masks=plans[1]['Plan']
        for k,r in masks.items():
            assert len(r)==len(d[p]) and r.count('0')==m
            assert all(f=='0' or v=='1'for f,v in zip(d['fixed'],r))
            assert sum(v=='0'and z=='1'for v,z in zip(r,d[p]))==(m if k=='inside' else 0)
        obs=defaultdict(list)
        for (state,a,i,j,n),doc in zip(x['labels'][2:],plans[2:],strict=True):
            if j=='sample':
                info=doc['Plan']
                assert info['mode']==c.MODES[a] and info['transfer']==(a=='gate')
                assert sorted(info['samples'][0])==[[v,1]for v,f in enumerate(d['fixed'])if f=='1']
                continue
            u=c.s.measure(doc,'native',n)
            if i<0:continue
            chooses=a in ('gate','transfer')
            assert u['path']==p if chooses else u['path']in ('ai','ia')
            assert u['reads']==(m if chooses and state=='inside'and not j else 0),(tag,state,a,i,j,u['reads'])
            obs[state,a,j].append(u)
        yield tag,x,obs
def report():
    for tag,x,z in cases():
        print(tag,[(state,[(a,c.pe(z[state,a,0]),c.pe(z[state,a,1]+z[state,a,2]))for a in x['params']['arms']]) for state in ('outside','inside')])
if __name__=='__main__':
    if '--guest'in sys.argv:c.t.guest(jobs,render)
    else:report()
