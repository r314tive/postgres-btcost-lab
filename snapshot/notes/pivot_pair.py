"""Observe splitters on the existing forward descent. Same key, opposite tails."""
import sys
if __package__:
    from . import batch_pair as p
else:
    import batch_pair as p
h,c,t=p.h,p.c,p.t
NAMES=['base','bmpivot','bmcharge']
def jobs():
    tab=dict(p.jobs())
    for tag,q in tab.items():
        yield tag,dict(q,order=NAMES if q['world']=='L' else NAMES[::-1])
    for n in (100224,783000):
        for world in ('L','R'):
            tag=f'n{n}-{world}-suffix'
            yield tag,dict(tab['n100000-'+world],tag=tag,n=n,suite='suffix',order=NAMES if world=='R' else NAMES[::-1])
def render(q):
    setup,probe,labels=p.render(q)
    if q['suite']=='suffix':
        n=q['n']
        end=n+1024
        setup=setup.replace('CREATE INDEX t_a',"""INSERT INTO t SELECT CASE WHEN i<=512 THEN 2 ELSE 1 END,1,
    CASE WHEN i<=512 THEN '00000001' ELSE '00000002' END,''
    FROM generate_series(1,1024) i ORDER BY i;
CREATE INDEX t_a""").replace('count(*)='+str(n+6024),'count(*)='+str(n+7048))
        setup=setup.replace(')='+str(n+512)+')',')='+str(end)+')').replace(')=512\n',')=1024\n')
        setup=setup.replace(')='+str(n+512)+'\n',')='+str(end)+'\n')
        probe=probe.replace("'stats',(SELECT","""'A_tail',(SELECT json_agg(ctid::text ORDER BY ctid DESC) FROM (SELECT ctid FROM t WHERE a='00000001' ORDER BY ctid DESC LIMIT 512) s),
        'I_tail',(SELECT json_agg(ctid::text ORDER BY ctid DESC) FROM (SELECT ctid FROM t WHERE id=1 ORDER BY ctid DESC LIMIT 512) s),
        'stats',(SELECT""")
    return setup,probe,labels
def cases():
    refs={n:[l,r] for n,l,r in p.cases()}
    left={}
    for tag,x in t.cases('pivot_pair',jobs,render):
        meta,z=p.view(x)
        n=x['params']['n']
        world=x['params']['world']
        if n in refs:
            old=refs[n][world=='R']
            assert old['base','native']['prices']==z['base','native']['prices']
            for v in NAMES[1:]:
                cur=z[v,'native']
                ref=old['bmfloor','native']
                assert ref['plan_b']==cur['plan_b']
                assert [l[1:6]for l in cur['trace']]==[l[1:6]for l in ref['trace']]
        if world=='L':
            left[n]=x,meta,z
            continue
        a,head,r=left.pop(n)
        assert p.metadata(meta)==p.metadata(head)
        assert [dict(i,relallvisible=0)for i in p.physical(a)]==[dict(i,relallvisible=0)for i in p.physical(x)]
        yield n,r,z,p.physical(a)==p.physical(x)
def report():
    for n,r,z,vm in cases():
        print('n',n,'physical match',vm)
        for side,ref in [('L',r),('R',z)]:
            for v in NAMES:
                row=ref[v,'native']
                print(side,v,row['path'],row['b'],row['plan_b'],row['best'],[[l[7],l[1],l[10],round(l[11],5),round(l[12],2)]for l in row['trace']])
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:report()
