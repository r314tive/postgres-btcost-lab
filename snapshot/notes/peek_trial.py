"""Reproduce the two competing peaks. Bind the planner's DEBUG1 counters to their statements."""
from fractions import Fraction
from collections import defaultdict
import inspect,sys,types
if __package__:
    from . import growth_swap as gs,look_dead as ld,cachetrial as ct
else:
    import growth_swap as gs,look_dead as ld,cachetrial as ct
t=ld.t
NAMES=['base','peek']
def jobs():
    for b,w,k,n in [(8,320,1,4500),(32,968,1,4500),(8,280,45,4500),(8,320,1,18000),(32,968,1,18000),(8,280,45,18000),
                    (8,1000,225,4500),(8,1000,225,18000)]:
        tag=f'b{b}-w{w}-k{k}-n{n}'
        yield tag,dict(tag=tag,block=b,k=k,width=w,n=n,shape='uniform',order=NAMES[::1 if n==4500 else -1])
def fixture(p):
    w,k,n=p['width'],p['k'],p['n']
    a=15001;b=a+n
    setup,_,_=gs.render(p)
    return setup[:setup.index('INSERT INTO t SELECT i,1+(i-1)%',setup.index('ANALYZE t;'))]+rf"""INSERT INTO t SELECT i,1+(i-1)%{k}, rpad('{a:06d}',{w},'q'),repeat('x',980) FROM generate_series({a},{b-1}) i;
INSERT INTO t SELECT {b},1+(i-1)%{k}, rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980) FROM generate_series({b},{b+n-1}) i;
VACUUM t;
"""
def keys(p):
    w,n=p['width'],p['n']
    return {name:f"rpad('{g:06d}',{w},'q'),{i}" for name,g,i in [
        ('X',15001,15001),('Y',15001+n,15001+n),('C',15001,15001+n),('R',12000,12000),('A',500001,500001)]}
def data(lines,labels,what,label):
    lines+=[r'\warn at '+str(len(labels)),what,r'\warn off']
    labels.append(label)
def main(p,args,streams):
    lines=['SET client_min_messages=debug1;']
    labels=[]
    for arm in ('key','id','custom','generic',*streams):
        mode='auto' if arm in streams else 'force_'+('custom' if arm=='custom' else 'generic')+'_plan'
        lines+=['SET plan_cache_mode='+mode+';','PREPARE probe(text,bigint) AS '+ld.routing.statement(arm)+';']
        if arm in streams:
            data(lines,labels,ct.snapshot(0),[arm,'counts',0])
            for i,k in enumerate(streams[arm],1):
                data(lines,labels,ld.EXPLAIN+'EXECUTE probe('+args[k]+');',[arm,k,i])
                data(lines,labels,ct.snapshot(i),[arm,'counts',i])
        else:
            for k,cmd in args.items():
                lines+=['EXECUTE probe('+cmd+r') \g /dev/null']
                for i in range(2):
                    data(lines,labels,ld.EXPLAIN+'EXECUTE probe('+cmd+');',[arm,k,i])
        lines+=['DEALLOCATE probe;']
    return '\n'.join(lines)+'\n',labels
def streams(p):
    return {'duo':'XY'*10,'tail':'R'*5+'X'*15,'prefix':'X'*5+'R'*15}
def render(p):
    return fixture(p),*main(p,keys(p),streams(p))
def guest(j,r):
    # Capture only the explicitly marked counters. Keep SQL, plans and all lab invariants.
    src=inspect.getsource(t.guest)
    assert src.count('raw=sql(probe)')==1
    src=src.replace('raw=sql(probe)',r"""proc=sp.run(['psql','-X','-qAt','-v','ON_ERROR_STOP=1','-d','trial','-f','-'],input=probe,text=True,cwd=H,env=env,capture_output=True,timeout=140)
        if proc.returncode:raise RuntimeError(proc.stderr[-1200:])
        raw=proc.stdout
        diag=[[] for lbl in labels]
        cur=None
        slots=[]
        for line in proc.stderr.splitlines():
            if line.startswith('at '):
                cur=int(line.split()[1])
                slots.append(cur)
            elif line=='off':cur=None
            elif cur is not None and 'labpeek ' in line:
                diag[cur].append(line.split('labpeek ',1)[1].split())
        assert slots==list(range(len(labels))),(slots[:5],proc.stderr[:400])""")
    src=src.replace('dict(v=v,plans=plans)','dict(v=v,plans=plans,diag=diag)')
    env=dict(vars(t));exec(src,env)
    env['guest'](j,r)
def summary(x,expected=lambda k:int(k not in ('A','C'))):
    refs={};auto=defaultdict(list)
    for part in x['parts']:
        v=part['v']
        for pos,((arm,k,i),doc,trace) in enumerate(zip(x['labels'],part['plans'],part['diag'],strict=True)):
            if k=='counts':
                ct._counts(doc,i)
                assert not trace
                continue
            r=ld.read_plan(doc)
            assert r['n']==expected(k),(arm,k,r)
            if arm in ('key','id','custom','generic'):
                chosen=arm
            else:
                before=ct._counts(part['plans'][pos-1],i-1)
                after=ct._counts(part['plans'][pos+1],i)
                delta=tuple(a-b for a,b in zip(after,before))
                assert delta in ((1,0),(0,1))
                chosen='generic' if delta[0]else 'custom'
            assert not trace or (v!='base' and chosen=='custom')
            r.update(v=v,arm=arm,k=k,pos=i,chosen=chosen,trace=trace)
            if arm==chosen:
                if i==0:refs[v,arm,k]=r
                else:
                    other=refs[v,arm,k]
                    assert (r['b'],r['path'])==(other['b'],other['path'])
                    refs[v,arm,k]=r
                if arm in ('key','id'):assert r['path']==('t_a'if arm=='key'else 't_by_id')
            else:
                ref=refs[v,chosen,k]
                assert (r['b'],r['path'])==(ref['b'],ref['path']),(r,ref)
                auto[v,arm].append(r)
    for r in list(refs.values())+[r for seq in auto.values()for r in seq]:
        k=r['k'];v=r['v']
        best=min(refs[v,a,k]['b']for a in ('key','id'))
        for a in ('key','id'):assert refs[v,a,k]['b']==refs['base',a,k]['b']
        r.update(best=best,ratio=Fraction(r['b'],best),all_ratio=Fraction(r['total_b'],best))
    return refs,auto
def cases():
    for tag,x in t.cases('peek_trial',jobs,render):
        yield tag,x,*summary(x)
def audit():
    xs=list(cases())
    for tag,x,refs,auto in xs:
        print(tag,[(k,r['path'],r['b'],r['plan_b'],len(r['trace']),r['trace'][:1])for k in ('X','Y','C','A')for r in [refs['peek','custom',k]]])
    totals(xs,NAMES)
def totals(xs,names):
    for v in names:
        for arm in ('custom','generic','auto'):
            rows=[]
            for tag,x,refs,auto in xs:
                if arm=='auto':rows+=[(tag,r)for (vv,a),seq in auto.items()if vv==v for r in seq]
                else:rows+=[(tag,r)for (vv,a,k),r in refs.items() if vv==v and a==arm]
            if not rows:continue
            print(v,arm,len(rows),*[sum(r[key]for tag,r in rows)for key in ('b','plan_b','total_b','best')],
                 max((r['ratio'],tag,r['k'])for tag,r in rows),sum(r['chosen']=='generic' for tag,r in rows))
if __name__=='__main__':
    if '--guest' in sys.argv:guest(jobs,render)
    else:audit()
