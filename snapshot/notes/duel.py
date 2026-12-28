"""Exact alternating scans with measured scheduling overhead and controls."""
import sys,hashlib
from pathlib import Path
from fractions import Fraction
if __package__:
    from . import meter as m, routing as r, triallab as t
else:
    import meter as m, routing as r, triallab as t
LIB='aabfdfad216818c023a6ec7d91a9a5b06bcd1b781b2aa9fdb802732430de5183'
BUILD=hashlib.sha256(Path(__file__).with_name('duel_build.py').read_bytes()).hexdigest()
M={'single':'0','alternate':'-1','unit':'1','four':'4','budget':':cut'}
def jobs():
    for tag,p in m.jobs():
        yield tag,dict(p,dual=LIB,dual_build=BUILD,duplicates=False)
        if p['mode']=='fresh' and 'dead' not in p:
            name=tag+'-dup'
            yield name,dict(p,tag=name,dual=LIB,dual_build=BUILD,duplicates=True)
def args(p):
    for k,i,n in r.keys(p):
        key="rpad('%06d',%d,'q')"%(8 if k=='added' else int(k[1:]),p['width']) if n else "'missing'"
        if p['duplicates']:
            if k=='g0':i,n=9315,5400
            elif k=='g5':n=20
            else:n=int(n>0)
        else:n=int(n>0)
        yield k,key,i,n
    yield 'missing_id',"rpad('000000',%d,'q')"%p['width'],30000,0
    yield 'wrong',"rpad('000000',%d,'q')"%p['width'],24000,0
    yield 'null','NULL',1,0
def render(p):
    load,_,_=m.render(p)
    if p['duplicates']:
        load+="""
UPDATE t SET id=9315 WHERE id<=5400 OR id BETWEEN 9315 AND 9334;
VACUUM (ANALYZE) t;
"""
    load+=rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_duel.so')),'hex')='{LIB}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
CREATE FUNCTION bt_duel(regclass,regclass,regclass,text,bigint,int) RETURNS bigint AS '$libdir/bt_duel','bt_duel'
 LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION bt_duel(regclass,regclass,regclass,text,bigint,int) FROM PUBLIC;
"""
    lines=[f"SET random_page_cost = {p['rpc']};",r.AUX+r" \gset"]
    labels=[]
    for a in ('generic','custom','key','id','meter',*M):
        if a=='meter':query=m.sql(':cut')
        elif a in M:
            query="SELECT $2 AS id FROM generate_series(1::bigint,bt_duel('t','t_a','t_by_id',$1,$2,"+M[a]+"))"
        else:query=r.statement(a)
        lines+=['BEGIN;',f"SET LOCAL plan_cache_mode = force_{'custom' if a=='custom' else 'generic'}_plan;",
                'PREPARE probe(text,bigint) AS '+query+';']
        for k,arg,i,n in args(p):
            cmd=f'EXECUTE probe({arg},{i})'
            lines.append(cmd+r" \g /dev/null")
            for rep in range(p['reps']):
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+cmd+';')
                labels.append([a,k,rep])
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('duel',jobs,render):
        assert x['aux_query']==r.AUX
        freq={k:n for k,arg,i,n in args(x['params'])}
        z={}
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            name,b,rows=t.metric(doc)
            assert rows==freq[k] and (b>0 or k=='null'),(tag,k,a,b,rows,freq[k])
            if rep==0:z.setdefault(k,{})[a]=b
            else:assert z[k][a]==b,(tag,k,a,z[k][a],b)
        yield tag,x,z
def audit():
    xs=list(cases())
    for which in ('original','held','duplicates'):
        group=[(tag,x,z) for tag,x,z in xs if ('duplicates' if x['params']['duplicates'] else 'held' if 'dead' in x['params'] else 'original')==which]
        for a in ('generic','custom','meter',*M):
            ys=[(Fraction(q[a],min(q['single'],q['alternate'])),tag,k,q[a]) for tag,x,z in group for k,q in z.items() if k!='null']
            print(which,a,len(ys),sum(y[-1] for y in ys),max(ys))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,r.AUX)
    else:audit()
