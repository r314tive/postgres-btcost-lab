"""Post-design joint response with controlled tails and a census of physical TIDs."""
import sys,random
from collections import Counter
if __package__:
    from . import edge_replay as e,edge_data as d
else:
    import edge_replay as e,edge_data as d
c,t=e.c,e.t
NAMES=['base','bmshrink','bmflip','bmleaf','bmturn','bmends','bmagree','bmspan']
AUX="""SELECT json_agg(ARRAY[split_part(substr(ctid::text,2),',',1)::int,
                 rtrim(split_part(ctid::text,',',2),')')::int,tenant_id,left(a,7)::int,((id-971000)/37)::int]
                 ORDER BY ctid) AS tids FROM t WHERE left(a,7)::int<100"""
def jobs():
    for tag,q in d.jobs():
        vs=NAMES[:];random.Random(tag+'final').shuffle(vs)
        yield tag,dict(c.params(q),order=vs,suite=q['effect'])
def render(q):
    return d.fixture(q)+c.load_hook(),*e.h.h.trace(*c.sql(q,d.keys(q)))
def merge(a,b,reverse=False):
    i=j=both=0
    while i<len(a) and j<len(b):
        x,y=a[i],b[j]
        i+=int(x>=y if reverse else x<=y);j+=int(y>=x if reverse else y<=x);both+=int(x==y)
    return [i,j,both]
def census(x,z,q,tids,params):
    for k,g,u,n in params:
        a=[(b,o)for b,o,j,l,v in tids if l==g]
        i=[(b,o)for b,o,j,l,v in tids if v==u and j==q['lead']]
        full=[(b,o)for b,o,j,l,v in tids if v==u]
        a_set=set(a);j=a_set&set(full)
        assert len(j)==n
        for limit in c.MEM:
            for arm,seq in [('ba',a),('bi',full)]:
                bm=z['base',limit,k,arm]
                assert bm['heap']==len({b for b,o in seq}) and bm['ix'][0][1]==len(seq)
            for v in ('bmends','bmagree','bmspan'):
                r=z[v,limit,k,'native']
                for first,last,visits,adj,gap,rpc,seq,pages,fee in r['spans']:
                    blocks=sorted({b for b,o in a})
                    assert first==blocks[0] and last==blocks[-1] and len(blocks)<=pages
                    assert rpc+sum(seq if y==x+1 else rpc for x,y in zip(blocks,blocks[1:]))<=fee
                lengths={}
                for trace in r['trace']:
                    col=trace[7]
                    stream=i if col else a
                    l=int(trace[1])
                    assert l<=len(stream) and (not trace[3] or l==len(stream))
                    assert len({b for b,o in stream[:l]})==trace[2]
                    lengths[col]=l
                tails={0:0,1:0}
                for col,left,right,*meta in r['edges']:
                    stream=i if col else a
                    left=int(left);right=int(right)
                    assert left==lengths[col] and left+right<=len(stream)
                    assert meta[:8]==[*stream[0],*stream[left-1],*stream[-right],*stream[-1]],(q['tag'],k,col,meta)
                    tails[col]=right
                if r['merges']:
                    front=merge(a[:lengths[0]],i[:lengths[1]])
                    back=merge(a[::-1][:tails[0]],i[::-1][:tails[1]],True)
                    for u in r['merges']:assert u[:6]==front+back,(q['tag'],k,u,front,back)
def cases():
    for tag,x in t.cases('edge_new',jobs,render):
        assert x['aux_query']==AUX
        z=e.summary(x)
        e.h.h.annotate(z,z)
        q=x['params']
        assert len(x['aux']['tids'])==q['rows']-d.UNIQUE
        census(x,z,q,x['aux']['tids'],d._arguments(q))
        yield tag,x,z
def report(xs):
    e.p.table(xs,names=NAMES)
    for suite in ('signal','neutral','reverse'):
        e.p.table(xs,suite,lambda q:q['suite']==suite,NAMES)
    for tag,x,z in xs:
        r=z['bmends',16384,'edge','native']
        print(tag,r['n'],r['merges'][:1],[(v,z[v,16384,'edge','native']['b'])for v in NAMES])
    e.p.changes(xs,'bmends','bmleaf')
if __name__=='__main__':
    if '--guest'in sys.argv:e.guest(jobs,render,AUX)
    else:report(list(cases()))
