"""Client-side cost of switching one U access. All cases use base on b8.
Pairs have independent database loads; the AB vs BA order alternates.
Both arms prepare afresh and use identical statements for the suffix.
"""
import inspect,sys,json
from statistics import median
from pathlib import Path
if __package__:from . import cold_transition as c
else:import cold_transition as c
s=c.s
t=c.t
NAMES=['base']
def jobs():
    orig=dict(c.jobs())['t002654-base-0']
    for i in range(10):
        for plain in (i%2,1-i%2):
            tag=f'client-p{i}-i{plain}'
            yield tag,dict(orig,tag=tag,plain=plain,release=int(i<8),pair=i,tail=20,client=s.CLIENT['8'])
def render(q):
    setup=c.render(q)[0]
    _,key,ver=s.arms(dict(q,flip=0))[0]
    lines=['SET random_page_cost = 1.1;','SET plan_cache_mode = force_generic_plan;']
    labels=[['start',0]]
    def episode(tag,count,plain=False):
        lines.extend(s.start('u'))
        lines.extend(['SET LOCAL enable_bitmapscan = off;']if plain else ['SET LOCAL enable_indexscan = off;','SET LOCAL enable_indexonlyscan = off;'])
        lines.append('!SELECT * FROM acct WHERE code=$1 AND ver=$2')
        for j in range(count):
            lines.append(f'?{key}|{ver}|1')
            labels.append([tag,j])
        lines.extend(['#','DEALLOCATE probe;','ROLLBACK;'])
        labels.append(['clock',count])
    episode('pre',4)
    if q['release']:lines.append("ROLLBACK PREPARED 'bt_hold';")
    episode('warm',3)
    episode('attempt',1,q['plain'])
    episode('next',q['tail'])
    labels.append(['end',0])
    return setup,'\n'.join(lines)+'\n',labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'cold-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        raw=sql(COUNTS)+run([exe],probe,timeout=125)+sql(COUNTS)""")
    src=src.replace('STATS=STATS,aux=aux','STATS=STATS,COUNTS=COUNTS,aux=aux')
    src=src.replace('physical_query=PHYS,statistics_query=STATS','physical_query=PHYS,statistics_query=STATS,counters_query=COUNTS')
    env=dict(vars(t),STATS=s.STATS,COUNTS=s.COUNTS)
    exec(src,env);env['guest'](jobs,render)
def cases():
    env=dict(vars(t),STATS=s.STATS)
    exec(inspect.getsource(t.cases),env)
    for tag,x in env['cases']('cold_cost',jobs,render):
        q=x['params'];stream=[]
        assert x['counters_query']==s.COUNTS
        for (k,i),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            z=doc['Plan']
            if k=='start':
                first=z
            elif k=='end':
                last=z
            elif k=='clock':
                assert z['C']==0 and z['G']==i
            else:
                assert z['ns']>0 and z['n']==1
                if k in ('attempt','next'):stream.append(z['ns']/1000)
        assert len(stream)==1+q['tail']
        assert first['horizon']==1 and last['horizon']==1-q['release']
        assert first['idx']['acct_u']==[0,0,0]
        scans,tids,heap=last['idx']['acct_u']
        assert scans==28 and heap==q['plain']
        assert tids==4399*8+20*(1 if q['release']and q['plain']else 4399)
        yield tag,x,stream
def report(xs):
    for release in (True,False):
        rows=[(x['params']['pair'],x['params']['plain'],s)for t,x,s in xs if bool(x['params']['release'])==release]
        idx={(i,j):rr for i,j,rr in rows}
        complete=sorted(i for i,j in idx if not j and (i,1)in idx)
        if not complete:continue
        for n in (1,2,3,4,5,10,21):
            rm=[(sum(idx[i,0][:n]),sum(idx[i,1][:n]))for i in complete]
            print(release,n,len(complete),[round(median(z),2)for z in zip(*rm)],
                  sum(y<x for x,y in rm),round(median(y/x for x,y in rm),4))
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
