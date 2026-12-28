"""Physical-prefix alternative on new hidden counts and the prior decision set."""
import sys
if __package__:from . import tail_hidden as d
else:import tail_hidden as d
v=d.v
s=v.s
t=v.t
h=v.h
NAMES=s.NAMES
ARMS=['auto','packed','work','physical']
PLUGIN={'source':'c443e56783f0d9286594b70cc65f82aa737d0456ba86fe3a2fe5eeb3f03b236d',
        '8':'b1a2321c28f5c279a75132decdda38eb0d827ddec048d1bef541eb74caa11ae3',
        '32':'7fa3e7035f30b8d07fa879236a309fa9fe7ee5c14405914bbfd5ab91d49e2375'}
def jobs():
    for b in (8,32):
        for hidden in (0,11,2053,25351):
            tag=f'hidden-b{b}-d{hidden}'
            q=dict(tag=tag,block=b,k=3,width=112,initial=9213,hidden=hidden,n=9213+512+hidden,
                   rows=9213+512+hidden,pattern='cluster',suite='physical')
            yield tag,dict(s.c.params(q,d.SEQ,7,ARMS),hook=PLUGIN[str(b)])
def control(a,j):return ('force_generic_plan',34)if a=='physical'else v.control(a,j)
def edit(txt):return v.edit(txt).replace('bt_tail_work','bt_tail_physical')
def render(q):
    sql,probe,labels=h.batch(q,s.fixture(q),s.args(q),control)
    return edit(sql),d.inject(q,edit(probe)),labels
def cases():
    from collections import defaultdict
    for tag,x in t.cases('tail_final',jobs,render):
        q=x['params'];z=defaultdict(list)
        for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            p=doc['Plan']
            assert n==p['Actual Rows']==1 and p['Actual Loops']==1
            if a!='auto':assert doc['Origin']=='G'and doc['Built']==1
            if a=='physical':
                limit=p['Limit']
                assert not p['Finished'] and p['Second TIDs']==min(limit,1+q['hidden'])
                assert p['Selected']==1+int(1+q['hidden']<limit)
            if a=='work':assert p['Finished']==p['Retained']==p['Second TIDs']==1
            z[name,a,i].append(dict(k=k,n=n,b=s.m.s.c.B(p),bp=p.get('Probe blocks',0),
                        pe=round(1000*(doc['Planning Time']+doc['Execution Time']))))
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        d.ARMS=ARMS;d.report(list(cases()))
