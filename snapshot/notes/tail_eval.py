"""Independent challenge for the new work threshold, including limits above 16.
Fixed primary comparison work vs keep (sum of 56 episode medians). The optional
work17 control isolates a change of the first budget only."""
import sys
if __package__:from . import tail_stress as v
else:import tail_stress as v
r=v.r
s=r.s
h=s.h
t=s.t
NAMES=s.NAMES
PLUGIN={'source':'a790e5d35bbc5f79503c3cf6cfa7e98a53c7956a6905befd94ab8df52c0b880b',
        '8':'8c1cc2f877a305c2418fe1b914afbc235449470fb03b36465e42659675417c9c',
        '32':'83d1e39db4dd58d57b4e8c894d519ad71f584c0553957f02859a62fa26212cc1'}
ARMS=['auto','a','i','packed','keep','work17','work']
ROUTE=dict(r.ROUTE,work=32,work17=33)
DESIGN=[(32,2,236,10811,3638,113,199,'cluster',17),
        (8,7,128,13402,4891,137,436,'mix',32),
        (32,14,428,15581,4800,301,371,'stripe',64),
        (8,24,192,16932,2131,320,672,'cluster',127),
        (32,49,116,22731,5843,653,445,'mix',18),
        (8,102,144,19117,5638,934,258,'stripe',256),
        (32,153,264,18715,3680,1677,648,'cluster',257),
        (8,312,216,21500,5122,2263,817,'mix',23)]
SEQ=dict(v.SEQ,cold_cut='GJFWECH',warm_cut='GJFWECH')
def groups(q):
    if not q['tag'].startswith('cost'):return v.groups(q)
    l,sm,j=q['large'],q['small'],DESIGN[int(q['tag'][4:6])-1][-1]
    return dict(v.original(q),T=(sm,2*l,1),F=(l,11,11),G=(l,j-1,j-1),J=(l,j,j),W=(l,j+1,1))
s.groups=groups
def jobs():
    for i,(*d,j) in enumerate(DESIGN,1):
        b,k,w,*_=d
        tag=f'cost{i:02d}-b{b}-k{k}-w{w}'
        q=s.params(tag,*d,'tail_eval',SEQ,5,ARMS)
        assert q['n']<=105000
        yield tag,dict(q,hook=PLUGIN[str(b)])
def control(a,j):return ('force_generic_plan',ROUTE[a])if a in ROUTE else h.setting(a,j)
def edit(txt):return r.edit(txt).replace('bt_tail_keep','bt_tail_work')
def render(q):
    sql,probe,labels=h.batch(q,s.fixture(q),s.args(q),control)
    return edit(sql),edit(probe),labels
def verify(q,p,k,a):
    if a not in ('work','work17'):return r.verify(q,p,k,a)
    x,y,z=groups(q)[k]
    i,j,d=p['First TIDs'],p['Second TIDs'],p['Runs']
    threshold=1200+q['k']*(70 if q['block']==8 else 170)
    assert p['Before']==1 and p['Target']==threshold
    assert 0<=d<=i<=min(8192,x) and bool(d)==bool(i)
    reached=4*i+14*d>=threshold
    if reached:assert 4*i+14*d<threshold+18 and p['Cap']==i
    else:assert i==min(8192,x) and p['Cap']==8193
    limit=min(257,max(17,1+i//5)) if a=='work' and reached else 17
    assert p['Limit']==limit and j==(min(limit,y) if reached else -1)
    done=int(reached and y<limit)
    assert p['Finished']==done and p['Selected']==1+done and p['Probe blocks']>0
    assert 0<=p['Retained']<limit
    if done:assert p['Retained']==z and not p.get('Plans')
    else:assert p['Plans'][0]['Actual Rows']==z and p['Plans'][0]['Index Name']=='t_a'
    return dict(pre=1,first=i,second=j,cap=p['Cap'],bp=p['Probe blocks'],done=done,
                path='ai'[done],runs=d,limit=limit)
def observe(x):
    before=r.verify;route=r.ROUTE
    def validate(q,p,k,a):return verify(q,p,k,a) if a in ('work','work17') else before(q,p,k,a)
    try:
        r.verify=validate;r.ROUTE=ROUTE
        return r.observe(x)
    finally:r.verify=before;r.ROUTE=route
def cases():
    for tag,x in t.cases('tail_eval',jobs,render):yield tag,x,observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        xs=list(cases())
        for k in list(SEQ)+['all']:
            print(k,[(a,sum(h.price(d[a])for _,name,d in h.episodes(xs)if k=='all'or name==k))for a in ARMS])
