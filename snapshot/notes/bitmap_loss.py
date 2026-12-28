"""Replay each child separately, then predict the AND without calling tbm_intersect."""
from pathlib import Path
import sys,hashlib
from collections import Counter,defaultdict
if __package__:
    from . import bitmap_layout as bl
else:
    import bitmap_layout as bl
c,t,d=bl.c,bl.t,bl.data
LIB={8:'d939748186fdf7b695809cf46a78827625dd96cb888f7c8565fb645fd9c7a132',
    32:'2cc99fa8bdaffae366ac0a5d6b693598de531a14632bbaef41fb18f0f69c58c6'}
BUILD=hashlib.sha256(Path(__file__).with_name('bitmap_loss_build.py').read_bytes()).hexdigest()
AUX="""SELECT w.*, (SELECT array_agg(cnt ORDER BY blk) FROM (
 SELECT split_part(substr(ctid::text,2),',',1)::int AS blk,count(*) AS cnt FROM t GROUP BY 1
 ) h) AS perpage FROM ("""+bl.AUX+") w"
def jobs():
    for tag,p in bl.jobs():
        yield tag,dict(p,lib=LIB[p['block']],repack_build=BUILD)
def step(p):
    if p['layout']=='striped':return (224,225)if p['block']==8 else (309,310)
    return ()
def render(p):
    setup=d.fixture(p)+c.load_hook()+rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_repack.so')),'hex')='{p['lib']}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
CREATE FUNCTION bt_repack(tid[],int) RETURNS text AS '$libdir/bt_repack','bt_repack' LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION bt_repack(tid[],int) FROM PUBLIC;
"""
    probes=[];labels=[]
    for k,a,i,count in d._arguments(p['n']):
        for arm,cond,order in [('a','a='+d._value(a,p['width']),'ctid'),('i','id='+str(i),'tenant_id,ctid')]:
            mem=c.MEM+(step(p) if k=='zero' else ())
            calls=','.join(f"bt_repack(tids,{m})::json"for m in mem)
            probes.append(f"""SELECT json_build_array(json_build_object('Plan',json_build_array({calls})))
FROM (SELECT coalesce(array_agg(ctid ORDER BY {order}),'{{}}'::tid[]) AS tids FROM t WHERE {cond}) v;""")
            labels.append(['witness',k,arm,list(mem)])
    if step(p):
        sql,extra=c.sql(p,{'zero':d.keys(p)['zero']},actions=('ba','bi','ai','ia'),mem=step(p))
        probes.append(sql);labels+=extra
    return setup,'\n'.join(probes)+'\n',labels
def sets(tids,a,i):
    res={'a':defaultdict(set),'i':defaultdict(set)}
    for b,o,tenant,g,h in tids:
        if g==a:res['a'][b].add(o)
        if h==i:res['i'][b].add(o)
    return res
def prediction(sets,lossy,perpage,order,idx):
    first,second=order
    left,right=sets[first],sets[second]
    ix1=idx[first];ix2=idx[second] if left else 0
    exact=loss=recheck=rows=0
    for b in left.keys()&right.keys():
        n=len(left[b]&right[b]);rows+=n
        if b in lossy[first]:
            loss+=1
            recheck+=perpage[b]-n
        elif b in lossy[second]:
            exact+=1
            recheck+=len(left[b])-n
        elif n:exact+=1
    return (ix1+ix2+exact+loss,exact,loss,recheck,rows,ix1,ix2)
def cases():
    refs={tag:(x,z)for tag,x,z in bl.cases()}
    for tag,x in t.cases('bitmap_loss',jobs,render):
        assert x['aux_query']==AUX
        ref,z=refs[tag]
        assert ref['aux']['tids']==x['aux']['tids']
        p=x['params'];aux=x['aux']
        assert sum(aux['perpage'])==p['rows'] and len(aux['perpage'])==next(r['relpages']for r in x['physical']if r['relname']=='t')
        witnesses={}
        for (q,k,arm,ml),doc in zip(x['labels'][:12],x['parts'][0]['plans'][:12]):
            assert q=='witness'
            for m,block in zip(ml,doc['Plan'],strict=True):
                witnesses[k,arm,m]=block
        if step(p):
            y=dict(x,labels=x['labels'][12:],parts=[dict(x['parts'][0],plans=x['parts'][0]['plans'][12:])])
            z.update(c.summary(y))
        for k,a,i,count in d._arguments(p['n']):
            ss=sets(aux['tids'],a,i)
            for m in c.MEM+(step(p) if k=='zero'else ()):
                loss={};idx={};cap=0
                for arm in 'ai':
                    r=z['base',m,k,'b'+arm]
                    idx[arm]=r['ix'][0][0]
                    block=witnesses[k,arm,m]
                    cap=block['capacity']
                    loss[arm]=set(block['pages'])
                    assert len(loss[arm])==r['lossy'] and block['exact']==r['exact'],(tag,m,k,arm,len(loss[arm]),r)
                    assert loss[arm]<=ss[arm].keys()
                for order in ('ai','ia'):
                    pred=prediction(ss,loss,aux['perpage'],order,idx)
                    r=z['base',m,k,order]
                    measured=tuple(r[h]for h in ('b','exact','lossy','recheck','n'))+tuple(arm[0]for arm in r['ix'])
                    assert pred==measured,(tag,m,k,order,pred,measured)
                    yield tag,m,k,order,pred,cap
def audit():
    xs=list(cases())
    print('validated',len(xs),'nonzero recheck',sum(z[4][3]>0 for z in xs))
    print('maximum rechecks',max((z[4][3],z[0],z[1],z[2],z[3]) for z in xs))
    for tag,m,k,order,pred,cap in xs:
        if 'k1-n3600-striped' in tag and k=='zero' and order=='ai':print(tag,m,cap,pred)
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,AUX)
    else:audit()
