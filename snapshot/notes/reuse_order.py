"""Same eight keys in two orders, then an identical long suffix."""
from statistics import median
import sys
if __package__:
    from . import reuse_hold as v
else:import reuse_hold as v
m=v.m
h=m.h
t=m.t
NAMES=['base']
ARMS=['auto','custom','generic','delay','mux7','auto7']
SUFFIX='LRL'*12
SEQ={'fast':'LLLLLRRR'+SUFFIX,'stuck':'RRRLLLLL'+SUFFIX}
def jobs():
    for tag,q in v.jobs():
        if q['pair']==2 and q['variant']=='a_rich':
            yield tag,m.params(dict(q,suite='order'),SEQ,9,ARMS)
def render(q):return v.render(q)
def cases():
    for tag,x in t.cases('reuse_order',jobs,render):
        yield tag,x,m.observe(x)
def study(z):
    p=z['fast','custom',0]
    L=p[0]['stamp'][3]
    R=p[5]['stamp'][3]-p[4]['stamp'][3]
    G=z['fast','generic',0][0]['stamp'][4]
    threshold=(G-L)/(R-L)
    print('costs L R G threshold',L,R,G,threshold)
    assert 4/10<threshold<3/5
    for name,seq in SEQ.items():
        assert sorted(seq[:8])==sorted('RRRLLLLL') and seq[8:]==SUFFIX
        if name=='fast':
            assert max(seq[:n].count('R')/n for n in range(5,len(seq)+1))==4/10
        for i in range(9):
            runs=z[name,'auto',i]
            assert ''.join(u['code']for u in runs)==('C'*44 if name=='fast'else 'C'*5+'G'*39)
            assert runs[5]['stamp'][0]==(7 if name=='fast'else 6)
        for a in ARMS:
            rr=[z[name,a,i]for i in range(9)]
            cost=[sum(u['pe']for u in run[8:]) for run in rr]
            print(name,a,h.price(rr),median(cost),min(cost),max(cost),[(k,median(u['pe']for run in rr for u in run[8:]if u['k']==k))for k in 'LR'])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:study(next(cases())[2])
