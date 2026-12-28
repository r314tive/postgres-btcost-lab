"""Frozen eight-way unforced wire sessions, plus an isolated counter build.
The entire sequence of versions is mirrored. Split instrumented plans
from actual timings. Force the seven alternatives in a separate session.
"""
import random,sys,inspect
from collections import defaultdict, Counter
from statistics import median
if __package__:from . import cacheflip_pivot as p,separator_stress as g
else:import cacheflip_pivot as p,separator_stress as g
c=p.c
hp=c.hp
u=c.s.u
t=c.t
d=p.d
V=['base','btedgeonly','btsepplain','btseproot','btsepunit','btseptid','btstride','btsepjump']
NAMES=V+['btmeter']
AUX=p.AUX.replace(' AS same',''' AS same,
 (SELECT json_agg(json_build_array(most_common_vals::text,most_common_freqs))
  FROM pg_stats WHERE schemaname=current_schema() AND tablename='t'
  AND attname='tenant_id' AND NOT inherited) AS tenant''')
def sample(q):
    vs=V.copy()
    random.Random(q['group']+'cut-time').shuffle(vs)
    if q['swap']:vs.reverse()
    return dict(q,order=vs+['btmeter']+vs[::-1],runs=15,reps=3)
def jobs():
    for tag,q in p.jobs():
        yield tag,sample(dict(q,plate='replay',group=q['source'],cut=126 if q['swap']else 86,
                             cuts=[] if q['swap']else [86],leaves=126))
    for tag,q in g.stream():
        yield tag,sample(dict(q,plate=q['stage']))
def render(q):
    params=dict(q,tag=q['group'])
    _,client,labels=u.pr.render(params)
    load,probe,lb=d.render1(params,p.fixture(q)if q['plate']=='replay'else g.fixture(q))
    tests,ex=hp.d.v.p.batch(dict(params,arms=['native'],reps=1))
    tests=tests.replace('force_custom_plan','force_generic_plan')
    text=client+'--BOUNDARY--\nSELECT 1 AS complete \\gset\n--FORCED--\n'+probe+tests
    return load,hp.p.keys(q,text),[['client',*r]for r in labels]+[['meter'if r[3]else'forced',*r[:3]]for r in lb]+[['generic',*r]for r in ex]
def run(jobs,render):
    env=dict(vars(c.s.e),jobs=jobs,render=render,AUX=AUX)
    exec(inspect.getsource(c.s.e.guest),env)
    env['guest']()
def plan(a):
    return a['path'],a['cost'],a['b'],a['search']
def cases(script='separator_wire',jobs=jobs,render=render,versions=V):
    for tag,x in t.cases(script,jobs,render):
        q=x['params'];z=defaultdict(list);f=defaultdict(list);cnt=Counter();states={}
        a=x['aux']
        assert x['aux_query']==AUX and a['actual']==q['actual']
        assert x['physical'][-1]['relpages']==q['target_pages']
        assert next(r['n_distinct'] for r in x['stats']if r['attname']=='tenant_id')==q['actual']
        assert 'LOAD' not in x['probe'].split('--FORCED--')[0] and 'lab.path' not in x['probe'].split('--FORCED--')[0]
        if 'groups'in q:assert a['groups']==q['groups']
        m=len(versions)
        assert sorted(q['order'][:m])==sorted(versions) and q['order']==q['order'][::-1]
        assert q['order'][m]=='btmeter' and len(q['order'])==2*m+1
        for j,part in enumerate(x['parts']):
            v=part['v'];second=int(j>m)
            for (kind,i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                if kind=='client':
                    raw=doc['Plan']
                    if not k:
                        assert raw['C']+raw['G']==8 and (raw['C']==8 if mode=='force_custom_plan'else raw['G']==8 if mode=='force_generic_plan'else raw['C']>=5)
                        if i>=0:
                            cnt[v,mode,raw['G']]+=1
                            assert states.setdefault((v,mode,i),raw['G'])==raw['G']
                    else:
                        assert raw['n']==1 and raw['ns']>0
                        if i>=0:z[v,mode,second,i].append(dict(k=k,pe=raw['ns']/1000))
                elif kind=='meter':
                    if v!='btmeter':assert doc['Plan']==[]
                    elif i=='i':
                        assert len(doc['Plan'])==len(d.COUNTERS)
                        record.update(zip(d.COUNTERS,doc['Plan']))
                else:
                    record=hp.p.p.s.h.s.measure(doc,i,1)
                    if k>=0:f[v,'generic'if kind=='generic'else i,mode].append(record)
        assert len(z)==(2*m+1)*3*q['runs'] and all(sorted(a['k']for a in rr)==list(range(1,9)) for rr in z.values())
        assert len(f)==(m+1)*9*8
        for (v,arm,key),rr in f.items():
            assert len(rr)==(1 if v=='btmeter'else 2)*(1 if arm=='generic'else q['reps'])
            assert len({plan(r)for r in rr})==1
            r=rr[0]
            assert plan(r)[2:]==plan(f['base',r['path'],key][0])[2:]
            if arm=='generic' or v in ('btmeter','btstride') or arm=='seq':
                assert plan(r)==plan(f['base',arm,key][0])
            if v=='btsepjump':assert plan(r)==plan(f['btsepunit',arm,key][0])
            if arm=='i'and v=='btmeter':assert len({tuple(y[k]for k in d.COUNTERS)for y in rr})==1
        for v in ['btmeter','btstride','btsepjump']:
            if v not in q['order']:continue
            ref='btsepunit'if v=='btsepjump'else 'base'
            assert all(states[ver,mode,i]==states[ref,mode,i] for (ver,mode,i)in states if ver==v)
        yield tag,x,z,cnt,f
def table(xs,mode='force_custom_plan',order=None,versions=V):
    return u.table([row[:4] for row in xs],mode,order,names=versions)
def brief(xs,versions=V):
    print(versions)
    for mode in c.MODES:
        prices=table(xs,mode,versions=versions)
        print(mode,[round(sum(r[v]for r in prices.values()),2)for v in versions])
    for tag,x,z,cnt,f in xs:
        q=x['params']
        print(tag,q['cut'],set(tuple(f['btmeter','i',k][0][i] for i in ('search','pages','forced2'))for k in range(1,9)),
              [f[v,'i',1][0]['cost'] for v in versions],[''.join(f[v,'native',k][0]['path']for k in range(1,9))for v in versions])
if __name__=='__main__':
    if '--guest'in sys.argv:run(jobs,render)
    else:brief(list(cases()))
