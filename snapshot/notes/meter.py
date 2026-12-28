"""Specialized physical work meter, paired against SQL alternatives on stock binary."""
import sys,hashlib
from fractions import Fraction
from pathlib import Path
if __package__:
    from . import routing as r, triallab as t, probe_dead as dead
else:
    import routing as r, triallab as t, probe_dead as dead
LIB='7c8cb93921f167ff21a238232beb62c594440b2f84043393cbd74dbd21c07f2a'
BUILD=hashlib.sha256(Path(__file__).with_name('meter_build.py').read_bytes()).hexdigest()
METER={'half':'greatest(1,:cut/2)','meter':':cut','twice':'2*:cut','open':'2147483647'}
def jobs():
    for gen in (r.jobs,dead.jobs):
        for tag,p in gen():
            yield tag,dict(p,order=['base'],build=BUILD,lib=LIB)
def sql(limit):
    return ("WITH g AS MATERIALIZED (SELECT bt_meter('t','t_a',$1,$2,"+limit+") AS n) "
            "SELECT $2 AS id FROM generate_series(1::bigint,(SELECT n FROM g)) UNION ALL "
            +r.statement('id')+" AND (SELECT n=-1 FROM g)")
def render(p):
    load,probe,labels=(dead.render(p) if 'dead' in p else r.render(p))
    load+=rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_meter.so')),'hex')='{LIB}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
CREATE FUNCTION bt_meter(regclass,regclass,text,bigint,int) RETURNS bigint AS '$libdir/bt_meter','bt_meter'
 LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION bt_meter(regclass,regclass,text,bigint,int) FROM PUBLIC;
"""
    lines=[]
    for a,limit in METER.items():
        lines+=['BEGIN;', 'SET LOCAL plan_cache_mode = force_generic_plan;',
                'PREPARE probe(text,bigint) AS '+sql(limit)+';']
        for k,i,n in r.keys(p):
            arg=f":'k_{k}'" if n else "'missing'"
            cmd=f'EXECUTE probe({arg},{i})'
            lines.append(cmd+r" \g /dev/null")
            for rep in range(p['reps']):
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+cmd+';')
                labels.append([a,k,rep])
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load,probe+'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('meter',jobs,render):
        assert x['aux_query']==r.AUX
        freq={k:n for k,i,n in r.keys(x['params'])}
        z={}
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            name,b,rows=t.metric(doc)
            assert rows==int(freq[k]>0) and b>0,(tag,k,a,b,rows)
            v=dict(b=b)
            if a in METER:
                ns=[n for n in t.nodes(doc['Plan']) if n.get('Actual Loops',0)>0]
                idx=[n['Index Name'] for n in ns if 'Index Name' in n]
                assert idx in ([],['t_by_id']),(tag,k,a,idx)
                gate=[n for n in ns if n.get('Subplan Name')=='CTE g']
                assert len(gate)==1
                v.update(fallback=bool(idx),work=t.metric({'Plan':gate[0]})[1])
                assert a!='open' or not idx
            if rep==0:z.setdefault(k,{})[a]=v
            else:assert z[k][a]==v,(tag,k,a,z[k][a],v)
        for k,q in z.items():
            best=min(q[a]['b'] for a in ('key','id','seq'))
            for v in q.values():v.update(best=best,r=Fraction(v['b'],best))
        yield tag,x,z
def audit():
    xs=list(cases())
    for held in (False,True):
        group=[(tag,x,z) for tag,x,z in xs if ('dead' in x['params'])==held]
        for a in list(r.ACTIONS[:6])+list(METER):
            ys=[(q[a],tag,k) for tag,x,z in group for k,q in z.items()]
            print('held' if held else 'original',a,len(ys),sum(y['b'] for y,_,_ in ys),max((y['r'],tag,k) for y,tag,k in ys),sum(y.get('fallback',0) for y,_,_ in ys))
        for tag,x,z in group:
            for k,q in z.items():
                for a in METER:
                    y=q[a]
                    assert y['b']==y['work']+y['fallback']*q['id']['b'],(tag,a,k,y,q['id'])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,r.AUX)
    else:audit()
