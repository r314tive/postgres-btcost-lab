"""Repeat workloads inside one backend. No value lookups from pg_statistic."""
import sys,hashlib
from pathlib import Path
from fractions import Fraction
from collections import Counter,defaultdict
if __package__:
    from . import cache_probe as cp,pager as pg
else:
    import cache_probe as cp,pager as pg
m,t=cp.m,cp.t
LIB={8:'6471db9cbb8bd6a990fe89dcb97de46e91eb35d326e4f10f4a56607fc09d0105',
    32:'b3a0aa2eec456593c864ac2d4c3904e122055ebf32818b7dddf97bbdd1c529c7'}
BUILD=hashlib.sha256(Path(__file__).with_name('hint_build.py').read_bytes()).hexdigest()
MODES=(0,2,3,4)
def params(cfg):
    b=cfg['block']
    return dict(cfg,order=['base'],hint=LIB[b],hint_build=BUILD,page=pg.LIB[b],page_build=pg.BUILD)
def jobs():
    for tag,cfg in m.jobs():yield tag,params(cfg)
def install(p):
    sql=pg.install(p)+rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_hint.so')),'hex')='{p['hint']}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
"""
    for fn,sig,ty in [('bt_last_hint','()','text'),('bt_hint','(regclass,regclass,regclass,text,bigint,int,int,int)','bigint')]:
        sql+=f"""CREATE FUNCTION {fn}{sig} RETURNS {ty} AS '$libdir/bt_hint','{fn}'
 LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION {fn}{sig} FROM PUBLIC;
"""
    return sql
def prepare(var,call):
    return f'PREPARE {var}(text,bigint) AS SELECT $2 AS id FROM generate_series(1::bigint,{call});'
def hint(mode,sid):
    return prepare('learn',f"bt_hint('t','t_a','t_by_id',$1,$2,1,{mode},{sid})")
EXPLAIN='EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) EXECUTE '
LOG="SELECT json_build_array(json_build_object('diagnostic',true,'Plan',bt_last_hint()::json));"
def control(lines,labels,keys,phase):
    for side in (0,1):
        lines+=[prepare('direct',f"bt_page('t','t_a','t_by_id',$1,$2,{-side},1)")]
        for k,arg in keys.items():
            lines+=[f'EXECUTE direct({arg})'+r" \g /dev/null"]
            for rep in range(2):
                lines+=[EXPLAIN+f'direct({arg});']
                labels.append(['direct',phase,k,side,rep])
        lines+=['DEALLOCATE direct;']
def play(lines,labels,mode,start,seq,keys):
    for i,k in enumerate(seq):
        lines+=[EXPLAIN+f'learn({keys[k]});',LOG]
        labels.extend([[q,start,k,mode,i] for q in ('run','trace')])
def render(p):
    lines=['SET plan_cache_mode = force_generic_plan;']
    labels=[]
    keys={k:f"rpad('{g:06d}',{p['width']},'q'),{i}" for k,g,i in m.args(p)}
    control(lines,labels,keys,'ref')
    lines+=[hint(0,0),'EXECUTE learn('+keys['H']+r') \g /dev/null','DEALLOCATE learn;']
    for mode in MODES:
        for i,start in enumerate(m.STARTS):
            lines+=[hint(mode,10*mode+i+1)]
            play(lines,labels,mode,start,m.schedule(start),keys)
            lines+=['DEALLOCATE learn;']
    return m.fixture(p)+install(p),'\n'.join(lines)+'\n',labels
def read(x,phase=lambda mode,start:'ref',expected=lambda k:int(k!='A')):
    refs={}
    pending=None
    for (q,start,k,side,i),doc in zip(x['labels'],x['parts'][0]['plans']):
        if q=='trace':
            assert pending[:4]==(start,k,side,i)
            b=pending[-1];pending=None
            hit,chosen,first,win,turns,u,v,n=doc['Plan']
            assert n==expected(k) and b==u+v and doc['diagnostic'],(k,b,doc)
            a=tuple(refs[phase(side,start),k,j] for j in (0,1))
            assert (u,v)[win]==a[win] and (u,v)[1-win]<=a[1-win],(a,doc)
            assert first>=1 and (hit or (chosen,first)==(0,1))
            yield dict(mode=side,start=start,k=k,pos=i,b=b,ref=a,best=min(a),hit=hit,first=first,chosen=chosen,win=win,turns=turns,u=u,v=v)
        else:
            assert pending is None
            path,b,n=t.metric(doc)
            assert n==expected(k) and path=='Function Scan',(k,path,b,n)
            if q=='direct':
                assert refs.setdefault((start,k,side),b)==b
            else:
                assert q=='run'
                pending=(start,k,side,i,b)
    assert pending is None
def cases():
    for tag,x in t.cases('cache_hint',jobs,render):
        assert x['aux_query']==m.AUX
        yield tag,x,list(read(x))
def audit():
    groups=defaultdict(list);delta=Counter()
    for (tag,x,rs),(s,y,z,refs,c) in zip(cases(),cp.cases(),strict=True):
        assert tag==s and x['aux']==y['aux'] and x['stats']==y['stats']
        p=x['params']
        group='wide' if p['width']>1020 else 'stale' if p['stale'] else 'fresh'
        for r in rs:
            k='absent' if r['k']=='A' else r['k']
            base=tuple(c['base',k,arm] for arm in ('key','id'))
            delta[tuple(a-b for a,b in zip(r['ref'],base))]+=1
            r.update(tag=tag,base=min(base))
            groups[r['mode'],group].append(r)
    print('C vs SQL',delta)
    for (mode,g),rs in sorted(groups.items()):
        print(mode,g,len(rs),{k:sum(r[k] for r in rs) for k in ('b','best','base','hit','turns')},
              'peak',max((Fraction(r['b'],r['best']),r['tag'],r['k']) for r in rs),
              'late',sum(r['b']-r['best'] for r in rs if r['hit']))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,m.AUX)
    else:audit()
