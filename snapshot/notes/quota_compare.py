"""Compare rescanning the winning index with consuming a complete list of root TIDs."""
import sys
if __package__:from . import quota_trial as c
else:import quota_trial as c
t=c.t
h=c.h
s=c.s
NAMES=c.NAMES
PLUGIN={'source':'4e74529f5c1a7696651f0c2997d2b68812b5bcecda440735cbd40ac53162dadc',
        '8':'d464f7706457b921bf1fd0831ed6f9fb03e05dbce712e4cb33423da3a1748543',
        '32':'3fdb0bc9e0b4e2f0df2e5f8ebc3c3d4656f78374a588adbc9092e29f0f697b2b'}
ROUTE=dict(c.ROUTE,save_i=44,save=45,clip=46,hard=47,soft=48,hard64=49,soft64=50)
ARMS=['auto','a','i','packed','trace','save_i','save','clip','hard','soft','hard64','soft64']
def control(a,j):return ('force_generic_plan',ROUTE[a])if a in ROUTE else h.setting(a,j)
def edit(txt):return c.edit(txt).replace('bt_tail_qbase','bt_tail_qreplay')
def params(q,suite,arms=ARMS):return dict(q,suite=suite,arms=arms,hook=PLUGIN[str(q['block'])],order=NAMES)
def jobs():
    for tag,q in c.jobs():yield tag,params(q,'quota_compare')
def batch(q,load,keys):
    sql,probe,labels=h.batch(q,load,keys,control)
    return edit(sql),edit(probe),labels
def render(q):return batch(q,s.fixture(q),s.args(q))
def observe(x,check=True,route=ROUTE):
    z=c.observe(x,route)
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        if route.get(a,0)<44:continue
        p=doc['Plan'];u=z[name,a,i][j];q=u['q'];mode=route[a]
        u.update(visible=p['Visible'],hot=p['Redirected'],delivery=p['Delivery'],pages=p['I pages'])
        assert p['Finished']==int(not p.get('Plans'))
        if p['Finished']:
            assert p['Retained']==n and u['b']==0
            assert 0<=u['hot']<=u['visible']<=256 and n<=u['visible'] and not q[3]
        if not check:continue
        assert u['x']==u['y']==1 and u['before']==1
        D=u['D'];pages=u['pages']
        cap=0 if mode<=46 else 64 if mode>=49 else min(384,max(16,8+(5*min(2*min(10000,D)+2,pages)+3)//4))
        assert q[0]==cap and q[2]==int(mode in (47,49))
        assert 0<q[1]<=u['bp']-u['delivery']
        if q[2]:assert q[1]<=cap
        if q[3]:
            assert q[1]>=cap>0 and u['path']=='a' and not u['done']
            continue
        x1,y1,_=s.groups(x['params'])[k]
        d=min(D,max(2,pages))if mode>=46 else D
        target=1200+min(d,10000)*(70 if x['params']['block']==8 else 170)
        assert u['target']==target
        amt=4*u['i']+14*u['runs']
        same=amt<target
        if same:assert u['i']==min(x1,8192) and u['j']==-1
        else:assert target<=amt<target+18 and u['j']==min(y1,u['lim'])
        alt=not same and y1<u['lim']
        assert u['path']==('i'if alt else 'a')
        assert u['done']==int(alt or (mode>=45 and same and x1<=256))
        if u['done']:assert u['visible']==(y1 if alt else x1)
    return z
def cases():
    for tag,x in t.cases('quota_compare',jobs,render):yield tag,x,observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:c.report(list(cases()),ARMS)
