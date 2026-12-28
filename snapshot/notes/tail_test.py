"""Compare full MCV, compressed and range summaries with the previous truncated profile."""
import sys
if __package__:
    from . import reuse_test as v
else:import reuse_test as v
m=v.m
h=m.h
t=m.t
NAMES=['base']
PLUGIN={'source':'9609a9c058652b5f89740c96a4d6a5f39f4d0db14a1976772dc07b478e7bc9bf',
        '8':'d2b4c0704350a1ed4589919be123004a0bd08df8987e02b960ed7030b1c4b785',
        '32':'52eb2d7b32d5e4313a05c2c88f2be7895c3da11f2d70ec8d18be9ec1cd3a2692'}
PROBE={'source':'6ba34f14ec9f06d2394cc2dad9a5cbcbc9bcbdedd5762fdb0c0187ecd2551391',
       '8':'d2457aa7e6d1a30a380777f4d5f2aa610e47cffdf14b5cf4083734eb42142cb2',
       '32':'d2457aa7e6d1a30a380777f4d5f2aa610e47cffdf14b5cf4083734eb42142cb2'}
AUX="""SELECT (SELECT most_common_vals::text::text[] FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited) AS a,
(SELECT most_common_vals::text::bigint[] FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='id' AND NOT inherited) AS id"""
EXTRA={'full':25,'packed':26,'range':27}
ARMS=['auto','generic','mux7','adapt','full','packed','range']
SEQ={'cold_empty':v.SEQ['cold_empty'],'cold_rank':'RPLQQLPRPLQR','warm_rank':'RPLQQLPRPLQR','warm_short':'LR'}
def params(q,seq=SEQ,reps=7,arms=ARMS):
    b=str(q['block'])
    return dict(h.params(q,arms,seq,reps),hook=PLUGIN[b],probe=PROBE[b])
def jobs():
    for tag,q in v.d.jobs():
        if q['pair']==1:yield tag,params(dict(q,suite='tail_test'))
def control(a,j):
    if a in EXTRA:return 'force_generic_plan',EXTRA[a]
    return v.a.control(a,j)
def args(q,d=v.d,codes=(20029,20046)):
    keys={k:d.keys(q)[label] for k,label in v.KEYS.items()}
    for k,j in zip('PQ',codes,strict=True):
        aa,ii=(17,j) if q['variant']=='a_rich' else (j,17)
        keys[k]=(f'{d._text(q,aa)},{d._id(ii)}',0)
    return keys
def edit(s):return s.replace('bt_aware','bt_tail_plugin').replace('bt_reuse','bt_tail_probe')
def batch(q,load,keys):
    sql,probe,labels=h.batch(q,load,keys,control)
    return edit(sql),edit(probe),labels
def render(q):
    return batch(q,v.d.fixture(q),args(q))
def observe(x):
    before=m.setting
    try:
        m.setting=control
        z=m.observe(x)
    finally:m.setting=before
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        u=z[name,a,i][j];p=doc['Plan']
        if u['code']=='G':
            assert doc['PlanTotal']>=doc['PlanUsed']>0
            u.update(used=doc['PlanUsed'],total=doc['PlanTotal'])
        if not u['mux'] or a=='mux7':continue
        assert p['Width Bytes']==x['params']['width'] and p['Unknown']==0
        assert p['Tested']==(16 if p['Low']!=p['High']and a!='cpu'else 0)
        if not j and p['Tested']:
            assert p['Resident']==(0 if name.startswith('cold') else 16)
        u.update(low=p['Low'],high=p['High'],tested=p['Tested'],hits=p['Resident'])
    return z
def cases():
    for tag,x in t.cases('tail_test',jobs,render):
        assert x['aux_query']==AUX
        yield tag,x,observe(x)
def report(xs,arms=ARMS):
    rows=list(h.episodes(xs))
    for k in list(xs[0][1]['params']['seq'])+['all']:
        print('time',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in arms])
    for tag,x,z in xs:
        k=next(iter(x['params']['seq']))
        print(tag,[(a,z[k,a,0][0]['used'],z[k,a,0][0]['total'])for a in arms if a not in ('custom','delay','auto')])
        print([(a,[(u['k'],u['inputs'][:2],u['path'])for u in z['cold_rank',a,0][:4]])for a in ('adapt','packed','range')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
