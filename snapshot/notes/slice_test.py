"""Trace schedules against direct, uninstrumented-in-SQL control paths."""
import hashlib,sys
from pathlib import Path
from fractions import Fraction
if __package__:
    from . import duel as d, routing as r, triallab as t
else:
    import duel as d, routing as r, triallab as t
LIB='b3a527b9c06c32ce1d01bdf905160fb793e11c46db0b8bd67feed7ace6062603'
BUILD=hashlib.sha256(Path(__file__).with_name('slice_build.py').read_bytes()).hexdigest()
M={'single':('0','1'),'alternate':('-1','1'),'unit':('1','1'),'budget':(':cut',':cut'),
   'front1':('1',':cut'),'front4':('4',':cut'),'middle':('1','greatest(4,:cut/2)')}
def jobs():
    for tag,p in d.jobs():yield tag,dict(p,slice=LIB,slice_build=BUILD)
def install():
    sql=rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_slice.so')),'hex')='{LIB}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
"""
    for fn,ty in [('bt_log','text'),('bt_slice','bigint')]:
        sig=fn+'(regclass,regclass,regclass,text,bigint,int,int)'
        sql+=f"""CREATE FUNCTION {sig} RETURNS {ty} AS '$libdir/bt_slice','{fn}'
 LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION {sig} FROM PUBLIC;
"""
    return sql
def test_sql(p,schedules,args,aux=r.AUX,ctrl=True):
    lines=[f"SET random_page_cost = {p['rpc']};",aux+r" \gset"]
    labels=[]
    for a in (['generic','custom','key','id'] if ctrl else [])+list(schedules):
        if a in schedules:
            step,first=schedules[a]
            call="('t','t_a','t_by_id',$1,$2,"+step+","+first+")"
            query="SELECT $2 AS id FROM generate_series(1::bigint,bt_slice"+call+")"
            log="SELECT json_build_array(json_build_object('Plan',bt_log"+call+"::json,'diagnostic',true))"
        else:query=r.statement(a)
        lines+=['BEGIN;',f"SET LOCAL plan_cache_mode = force_{'custom' if a=='custom' else 'generic'}_plan;",
                'PREPARE probe(text,bigint) AS '+query+';']
        if a in schedules:lines+=['PREPARE diag(text,bigint) AS '+log+';']
        for k,arg,i,n in args:
            cmd=f'EXECUTE probe({arg},{i})'
            lines.append(cmd+r" \g /dev/null")
            for rep in range(p['reps']):
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+cmd+';')
                labels.append([a,k,rep])
            if a in schedules:
                lines.append(f'EXECUTE diag({arg},{i});')
                labels.append([a,k,-1])
        if a in schedules:lines+=['DEALLOCATE diag;']
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return '\n'.join(lines)+'\n',labels
def render(p):
    load,_,_=d.render(p)
    sql,labels=test_sql(p,M,list(d.args(p)))
    return load+install(),sql,labels
def verify_trace(turns,step,first):
    b=[0,0]
    for j,(side,limit,total,idx,batches,tids,searches,stop,matched) in enumerate(turns):
        assert side==(1 if step==-1 else j%2)
        assert limit==(0 if step<=0 else first if j==0 else b[1-side]+step-b[side])
        assert total>=idx>=0 and min(batches,tids,searches,matched)>=0
        assert not idx or batches>0
        assert stop==int(j<len(turns)-1)
        if stop:assert total>=limit>0
        b[side]+=total
    return sum(b)
def read(x,expected,params):
    data={}
    logs={}
    for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
        if rep==-1:
            assert doc['diagnostic']
            if k=='null':
                assert doc['Plan'] is None and data[k][a]==0
                continue
            assert doc['Plan']['answer']==expected[k]
            trace=doc['Plan']['turns']
            assert data[k][a]==verify_trace(trace,*params[a]),(a,k,trace[:2],data[k][a])
            logs.setdefault(k,{})[a]=trace
            continue
        name,b,rows=t.metric(doc)
        assert rows==expected[k] and (b>0 or k=='null'),(x['params']['tag'],a,k,b,rows,expected[k])
        if rep==0:data.setdefault(k,{})[a]=b
        else:assert data[k][a]==b,(a,k,data[k][a],b)
    return data,logs
def settings(c):
    return {'single':(0,1),'alternate':(-1,1),'unit':(1,1),'budget':(c,c),
            'front1':(1,c),'front4':(4,c),'middle':(1,max(4,c//2))}
def cases():
    other={tag:z for tag,_,z in d.cases()}
    for tag,x in t.cases('slice_test',jobs,render):
        assert x['aux_query']==r.AUX
        expected={k:n for k,arg,i,n in d.args(x['params'])}
        z,log=read(x,expected,settings(x['aux']['cut']))
        for k,q in z.items():
            for a in ('single','alternate','unit','budget','key','id','custom','generic'):
                assert q[a]==other[tag][k][a],(tag,k,a,q[a],other[tag][k][a])
        yield tag,x,z,log
def summarize(obs,schedules):
    for a in schedules:
        ys=[(Fraction(q[a],min(q['single'],q['alternate'])),tag,k,q[a]) for tag,k,q in obs]
        print(a,len(ys),sum(y[-1] for y in ys),max(ys),'R>2',sum(y[0]>2 for y in ys),'R>3',sum(y[0]>3 for y in ys))
def audit():
    xs=list(cases())
    obs=[(tag,k,q) for tag,x,z,logs in xs for k,q in z.items() if k!='null']
    summarize(obs,M)
    for tag,x,z,logs in xs:
        if tag=='b8-w1000-k180-other':print(tag,'g7',logs['g7']['unit'])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,r.AUX)
    else:audit()
