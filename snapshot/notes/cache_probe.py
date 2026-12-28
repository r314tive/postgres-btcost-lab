"""Independent priming and direct per-query arm controls, including stale and wide keys."""
import sys
from collections import defaultdict,Counter
from fractions import Fraction
if __package__:
    from . import cache_multi as m, routing
else:
    import cache_multi as m, routing
t=m.t
jobs=m.jobs
def sql(p):
    load,probe,labels=m.sql(p)
    prefix=[f"SET random_page_cost = {p['rpc']};","SET plan_cache_mode = force_generic_plan;"]
    new=[]
    for arm in ('key','id'):
        prefix.append('PREPARE isolated(text,bigint) AS '+routing.statement(arm)+';')
        for k,g,i in m.args(p):
            call=f"EXECUTE isolated(rpad('{g:06d}',{p['width']},'q'),{i})"
            prefix.append(call+r' \g /dev/null')
            for rep in range(2):
                prefix.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+call+';')
                new.append([arm,('absent' if k=='A' else k),rep])
        prefix+=['DEALLOCATE isolated;']
    return load,'\n'.join(prefix)+'\n'+probe,new+labels
def summarize(x):
    count=4*len(m.KEYS)
    controls={}
    for part in x['parts']:
        v=part['v']
        for (arm,k,rep),doc in zip(x['labels'][:count],part['plans'][:count]):
            path,b,rows=t.metric(doc)
            assert path==('t_a' if arm=='key' else 't_by_id') and rows==int(k!='absent')
            if rep==0:controls[v,k,arm]=b
            else:assert b==controls[v,k,arm]
    body=dict(x,labels=x['labels'][count:],parts=[dict(z,plans=z['plans'][count:])for z in x['parts']])
    z,refs=m.summarize(body,True)
    return z,refs,controls
def cases():
    for tag,x in t.cases('cache_probe',jobs,sql):
        assert x['aux_query']==m.AUX
        yield tag,x,*summarize(x)
def audit():
    xs=list(cases())
    cold={tag:x for tag,x,z,refs in m.cases()}
    delta=Counter()
    for tag,x,z,refs,c in xs:
        assert cold[tag]['stats']==x['stats'] and cold[tag]['aux']==x['aux']
        for r in m.measure(cold[tag]):
            other=refs[r['v'],'force_'+r['chosen']+'_plan',r['key']]
            if r['b']!=other['b']:
                assert r['pos']==1 and r['key']=='H'
                delta[r['b']-other['b']]+=1
    print('cold mismatches',delta)
    for v in m.NAMES:
        for group in ('fresh','stale','wide'):
            ys=[]
            for tag,x,z,refs,c in xs:
                if ('wide' if x['params']['width']>1020 else 'stale' if x['params']['stale'] else 'fresh')!=group:continue
                for start in m.STARTS:
                    rs=z[v,'auto',start]
                    b=sum(r['b'] for r in rs)
                    best=sum(min(c[v,r['key'],a]for a in ('key','id')) for r in rs)
                    ys.append((Fraction(b,best),tag,start,b,best,rs[-1]['generic']))
            print(v,group,len(ys),sum(y[3] for y in ys),sum(y[4]for y in ys),sum(y[5] for y in ys),max(ys))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,sql,m.AUX)
    else:audit()
