"""Exercise HOT links, filtered candidates, duplicate answers and invisible versions."""
import sys
if __package__:from . import quota_compare as v
else:import quota_compare as v
c=v.c
s=v.s
t=v.t
h=v.h
NAMES=v.NAMES
ARMS=['auto','a','i','packed','trace','save','clip','hard','soft','hard64']
SEQ={'warm_mix':'FGTJCXU','warm_reverse':'JTCFXGU'}
original=s.groups
def groups(q):
    if not q['tag'].startswith('qhot'):return original(q)
    l=q['large']
    return {'X':(l,1,1),'U':(1,1,1),'C':(l,0,0),'F':(l,11,11),'G':(l,14,7),
            'T':(4,l,3),'J':(l,19,0)}
s.groups=groups
def jobs():
    for b,k,w in [(8,2,100),(32,13,256),(8,73,176)]:
        for phase in ('hot','remove'):
            tag=f'qhot-b{b}-k{k}-{phase}'
            q=s.params(tag,b,k,w,7191,2420,29,60,'mix','quota_hot',SEQ,4,ARMS)
            yield tag,dict(v.params(q,'quota_hot',ARMS),phase=phase)
def fixture(q):return s.fixture(q).replace('WITH(autovacuum_enabled=false,parallel_workers=0)','WITH(autovacuum_enabled=false,parallel_workers=0,fillfactor=38)')
def keys(q):
    keys=s.args(q)
    if q['phase']=='remove':
        for k in ('F','G','X'):keys[k]=(keys[k][0],0)
    return keys
def inject(q,probe):
    # All committed rows preceding this transaction are untouched on rollback.
    bound=3100000019+43*len(groups(q))
    small=s.bind(q,len(groups(q))).rsplit(',',1)[0]
    update=f"UPDATE t SET pad=repeat('m',140) WHERE id<={bound} AND a<={small};"
    if q['phase']=='remove':
        ids=','.join(s.bind(q,i).rsplit(',',1)[1]for i,k in enumerate(groups(q),1)if k in ('F','G','X'))
        update+=f'\nDELETE FROM t WHERE id IN ({ids});'
    token="SET LOCAL work_mem='16384kB';"
    assert probe.count(token)==1
    return probe.replace(token,token+'\n'+update)
def render(q):
    sql,probe,labels=v.batch(q,fixture(q),keys(q))
    return sql,inject(q,probe),labels
def cases():
    for tag,x in t.cases('quota_hot',jobs,render):
        z=v.observe(x,False)
        assert any(u.get('hot',0) for rr in z.values() for u in rr)
        for (k,a,i),rr in z.items():
            for u in rr:
                if not u.get('done'):continue
                if u['k'] in 'FXG'and x['params']['phase']=='remove':
                    assert u['visible']==u['hot']==u['n']==0
                else:assert u['hot']==u['n'],(tag,a,u)
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for tag,x,z in cases():
            print(tag,[(u['k'],u['hot'],u['visible'],u['n'])for u in z['warm_mix','hard',0]])
