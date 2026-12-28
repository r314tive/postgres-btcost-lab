"""Prospective disjoint panels, with four known anchors kept apart."""
if __package__:from . import heap_plan as hp,tid_stress as stress
else:import heap_plan as hp,tid_stress as stress
DESIGN=[(5,16384,152),(19,24315,203),(33,35613,240),(69,29700,149),(107,51791,174),(148,43890,117),(-1,35237,192),(-2,49811,127)]
SIZES=[18,41,95,148,321,559,1180,2040]
WITNESS=['twin-b32-n40960-cluster','twin-b32-n32768-cluster','fresh-b32-g91-k588','short-b32-g3-k6017']
def stream():
    for tag,q in hp.stream():
        if tag in WITNESS:yield tag,dict(q,panel='witness',group=tag)
    for tag,q in stress.stream():yield tag,dict(q,panel=q['stage'],group=q['stage'])
    for b,L in ((8,261),(32,1051)):
        for j,(g,n,w)in enumerate(DESIGN):
            G=g if g>0 else L+3 if g==-1 else L*2+5
            K=round(n/G)
            tag=f'tid-new-b{b}-d{j}'
            ranks=[(G-1)*((3*i+2*j+1)%8)//7 for i in range(8)]
            sizes=[v+j*(3+i*i)for i,v in enumerate(SIZES)]
            q=dict(tag=tag,k=19,initial=76,n=G*K,width=w,block=b,layout='fan',
                   arms=hp.p.p.ARM,sizes=sizes,hook=hp.d.c.LIB,hook_build=hp.d.c.BUILD,
                   L=L,per=G,actual=K,ranks=ranks,offsets=[r*K for r in ranks],
                   panel='fan' if g>0 else 'long',group='regular'+str(j))
            assert K>8 and sum(sizes)+2000<q['n']
            yield tag,hp.p.v.params(q,'tid_fan')
def fixture(q):
    if q['panel'] in ('tid_grid','tid_tail'):return stress.fixture(q)
    sql=hp.fixture(q)
    if q['panel']!='witness':
        assert sql.count('hashint4(i+147)')==1
        sql=sql.replace('hashint4(i+147)','hashint4(i+1021)')
    return sql
