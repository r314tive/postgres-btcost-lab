"""Counterexample to bounding work by LIMIT on visible tuples. Synthetic data only."""
import sys,math
from fractions import Fraction
if __package__:
    from . import routing as r, triallab as t
else:
    import routing as r, triallab as t
def jobs():
    for _,q in r.jobs():
        if q['mode']!='fresh':continue
        for g in ('other','g7','absent','g0'):
            tag=q['tag'].split('-fresh')[0]+'-'+g
            yield tag,dict(q,tag=tag,dead=g,ghosts=6000,order=['base'])
def render(p):
    load,probe,labels=r.render(p)
    w,k=p['width'],p['tenants']
    key={'other':"rpad('999999',%s,'q')"%w,'g7':"rpad('000007',%s,'q')"%w,'g0':"rpad('000000',%s,'q')"%w,'absent':"'missing'"}[p['dead']]
    prefix=rf"""BEGIN;
SELECT pg_current_xact_id() AS held_xid \gset
PREPARE TRANSACTION 'bt_hold';
INSERT INTO t SELECT -i,1+(i-1)%{k},{key},repeat('x',980) FROM generate_series(1,{p['ghosts']}) i;
DELETE FROM t WHERE id<0;
SELECT 1 / ((count(*)=1)::int) AS hold_ok FROM pg_prepared_xacts WHERE gid='bt_hold' AND transaction=:'held_xid'::xid \gset
"""
    assert load.count("SELECT setseed")==1
    load=load.replace("SELECT setseed",prefix+"SELECT setseed")
    return load,probe,labels
def cases():
    for tag,x in t.cases('probe_dead',jobs,render):
        p=x['params']
        assert x['aux_query']==r.AUX
        phys={v['relname']:v for v in x['physical']}
        cut=x['aux']['cut']
        assert cut==math.ceil(min(2*p['tenants']+3,math.sqrt(2)*phys['t_by_id']['relpages']))
        assert phys['t']['relallvisible']<phys['t']['relpages']
        freq={k:n for k,i,n in r.keys(p)}
        z={}
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            name,b,rows=t.metric(doc)
            assert rows==int(freq[k]>0) and b>0
            ns=[n for n in t.nodes(doc['Plan']) if n.get('Actual Loops',0)>0]
            idx=[n['Index Name'] for n in ns if 'Index Name' in n]
            v=dict(b=b,path=idx)
            if a=='probe':
                assert ('t_by_id' in idx)==(freq[k]>=cut)
                gate=[n for n in ns if n['Node Type']=='Limit']
                assert len(gate)==1
                child=gate[0]['Plans'][0]
                v.update(probe=t.metric({'Plan':gate[0]})[1],method=child['Node Type'],seen=child['Actual Rows'],heap=child.get('Heap Fetches'))
                assert v['seen']==min(cut,freq[k])
            if rep==0:z.setdefault(k,{})[a]=v
            else:assert z[k][a]==v
        for k,q in z.items():
            best=min(q[a]['b'] for a in ('key','id','seq'))
            for v in q.values():v.update(best=best,r=Fraction(v['b'],best))
        yield tag,x,z
def audit():
    xs=list(cases())
    for tag,x,z in xs:
        p=x['params']
        k=p['dead'] if p['dead']!='other' else 'g7'
        q=z[k]
        v=q['probe']
        print(tag,k,x['aux']['cut'],v['method'],v['seen'],v['heap'],v['probe'],*(q[a]['b'] for a in ('key','id','custom','counted','probe')),v['r'])
    for a in r.ACTIONS[:6]:
        obs=[(q[a]['r'],tag,k,q[a]['b']) for tag,x,z in xs for k,q in z.items()]
        print(a,len(obs),sum(o[-1] for o in obs),max(obs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,r.AUX)
    else:audit()
