"""Resume after a primitive or page step. Reuse the initial 32 paired fixtures."""
import sys,hashlib
from pathlib import Path
from collections import Counter
if __package__:
    from . import slice_test as s
else:
    import slice_test as s
r,t,d=s.r,s.t,s.d
LIB={8:'11d2674129ecd535251ec14269ef3a0ca336f1eb6b6b584f8118c8f76287733b',
    32:'e6e6987be0bfe685534e67caf49da9acbd6410f1067ab2588c1d6e2910787a35'}
BUILD=hashlib.sha256(Path(__file__).with_name('pager_build.py').read_bytes()).hexdigest()
M={'single':('0','1'),'alternate':('-1','1'),'unit':('1','1'),'budget':(':cut',':cut'),
   'early':('1','4'),'eight':('1','8'),'chunk':('4','8')}
def jobs():
    for tag,p in s.jobs():yield tag,dict(p,page=LIB[p['block']],page_build=BUILD)
def replace(sql):return sql.replace('bt_slice','bt_page').replace('bt_log','bt_plog')
def install(p):
    return replace(s.install().replace(s.LIB,LIB[p['block']]))
def render(p):
    load,_,_=d.render(p)
    sql,labels=s.test_sql(p,M,list(d.args(p)))
    return load+install(p),replace(sql),labels
def read(x,expected,params):
    pending={}
    for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
        if rep!=-1 or k=='null':continue
        turns=doc['Plan']['turns']
        pending[a,k]=[turn[9] for turn in turns]
        for turn in turns:
            assert len(turn)==10 and turn[9] in (0,1,2)
            assert not turn[9] or (turn[7] and turn[4]>=1)
            turn.pop()
    try:
        z,logs=s.read(x,expected,params)
    finally:
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            if rep!=-1 or k=='null':continue
            for turn,v in zip(doc['Plan']['turns'],pending[a,k]):turn.append(v)
    return z,logs
def cases():
    other={tag:z for tag,x,z,l in s.cases()}
    for tag,x in t.cases('pager',jobs,render):
        assert x['aux_query']==r.AUX
        expected={k:n for k,arg,i,n in d.args(x['params'])}
        c=x['aux']['cut']
        params={a:(int(u.replace(':cut',str(c))),int(v.replace(':cut',str(c)))) for a,(u,v) in M.items()}
        z,log=read(x,expected,params)
        for k,q in z.items():
            for a in ('single','alternate','key','id','custom','generic'):
                assert q[a]==other[tag][k][a],(tag,k,a,q[a],other[tag][k][a])
        yield tag,x,z,log
def stats(xs,schedules):
    obs=[(tag,k,q) for tag,x,z,logs in xs for k,q in z.items() if k!='null']
    s.summarize(obs,schedules)
    for a in schedules:
        turns=[turn for tag,x,z,logs in xs for k,history in logs.items() for turn in history[a]]
        print(a,'events',Counter(t[9] for t in turns),'overshoot',max(t[2]-t[1] for t in turns))
def audit():
    xs=list(cases())
    stats(xs,['unit','early','eight','chunk','budget'])
    for tag,x,z,logs in xs:
        if tag=='b8-w1000-k180-other':print(tag,'g7',logs['g7']['unit'])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,r.AUX)
    else:audit()
