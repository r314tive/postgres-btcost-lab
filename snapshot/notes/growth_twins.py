"""Two unseen groups concentrated in opposite indexes on the very same table."""
import sys
from fractions import Fraction
if __package__:
    from . import growth_swap as gs,cache_hint as ch
else:
    import growth_swap as gs,cache_hint as ch
t=ch.t
def jobs():
    for b,w,k,n in [(8,320,1,4500),(32,968,1,4500),(8,280,45,4500),(8,320,1,18000),(32,968,1,18000),(8,280,45,18000)]:
        tag=f'b{b}-w{w}-k{k}-n{n}'
        p=ch.params(dict(tag=tag,block=b,k=k,width=w,n=n,shape='uniform'))
        yield tag,dict(p,order=['base','surplus'])
def render(p):
    w,k,n=p['width'],p['k'],p['n']
    a=15001;b=a+n
    setup,_,_=gs.render(p)
    setup=setup[:setup.index('INSERT INTO t SELECT i,1+(i-1)%',setup.index('ANALYZE t;'))]+rf"""INSERT INTO t SELECT i,1+(i-1)%{k}, rpad('{a:06d}',{w},'q'),repeat('x',980) FROM generate_series({a},{b-1}) i;
INSERT INTO t SELECT {b},1+(i-1)%{k}, rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980) FROM generate_series({b},{b+n-1}) i;
VACUUM t;
"""+ch.install(p)
    keys={name:f"rpad('{g:06d}',{w},'q'),{g}"for name,g in [('X',a),('Y',b)]}
    lines=[];labels=[]
    for arm in ['key','id','custom','generic']:
        mode='custom' if arm=='custom' else 'generic'
        lines+=['SET plan_cache_mode=force_'+mode+'_plan;','PREPARE isolated(text,bigint) AS '+gs.s.cp.routing.statement(arm)+';']
        for key,arg in keys.items():
            call=f"EXECUTE isolated({arg})"
            lines.append(call+r' \g /dev/null')
            for rep in range(2):
                lines+=['EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+call+';']
                labels.append([arm,key,rep])
        lines+=['DEALLOCATE isolated;']
    ch.control(lines,labels,keys,'ref')
    lines+=[ch.hint(0,0),'EXECUTE learn('+keys['X']+r') \g /dev/null','DEALLOCATE learn;']
    for mode in (0,2):
        lines+=[ch.hint(mode,mode+1)]
        ch.play(lines,labels,mode,'switch','XY'*5,keys)
        lines+=['DEALLOCATE learn;']
    return setup,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('growth_twins',jobs,render):
        out={}
        for part in x['parts']:
            v=part['v']; d={}
            for (arm,k,i),doc in zip(x['labels'][:16],part['plans'][:16]):
                path,b,n=t.metric(doc)
                assert n==1 and (arm not in ('key','id') or path==('t_a' if arm=='key' else 't_by_id'))
                row=(path,b,doc['Plan']['Total Cost'])
                assert d.setdefault((k,arm),row)==row
            y=dict(x,labels=x['labels'][16:],parts=[dict(part,plans=part['plans'][16:])])
            rs=list(ch.read(y))
            for r in rs:
                assert r['ref']==tuple(d[r['k'],arm][1] for arm in ('key','id'))
            for arm in ('custom','generic'):
                assert d['X',arm][::2]==d['Y',arm][::2]
            out[v]=d,rs
        yield tag,x,out
def audit():
    for tag,x,out in cases():
        d,rs=out['base']
        a,b,c,e=(d[key,arm][1]for key in 'XY' for arm in ('key','id'))
        assert a>b and c<e
        A,B=Fraction(a,b),Fraction(e,c)
        prob=(B-1)/(A+B-2)
        print(tag,(a,b,c,e),'minimax',float(min(A,B)),'mixed',float(1+prob*(A-1)),
              'plans',[(v,u['X','custom'][::2],u['X','generic'][::2])for v,(u,rr)in out.items()],
              'B',5*(b+c),*[sum(r['b']for r in rs if r['mode']==i)for i in (0,2)])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
