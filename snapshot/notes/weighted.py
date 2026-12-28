"""Apply a bounded service ratio, including when a prior winner becomes expensive."""
import hashlib,sys,types
from pathlib import Path
from collections import defaultdict,Counter
from fractions import Fraction
if __package__:
    from . import hint_change as shift
else:
    import hint_change as shift
ch,t=shift.ch,shift.t
LIB={8:'adb65c9542fa369c6e8bb65d9f25584d4b7d288e3b139c437a56db5f8a8d5240',
    32:'41dd095cee0c7f1974e12ed3c0c327a6e6800cef15ce892affacce0309cd097f'}
BUILD=hashlib.sha256(Path(__file__).with_name('weighted_build.py').read_bytes()).hexdigest()
M=(1,2,4,8,16,104)
def jobs():
    for moving,mod in ((True,shift),(False,ch)):
        for tag,p in mod.jobs():
            yield tag,dict(p,moving=moving,hint=LIB[p['block']],weighted_build=BUILD)
def render(p):
    if p['moving']:
        f=types.FunctionType(shift.render.__code__,dict(vars(shift),range=lambda n:M))
    else:
        f=types.FunctionType(ch.render.__code__,dict(vars(ch),MODES=M))
    setup,probe,labels=f(p)
    def rep(s):return s.replace('bt_last_hint','bt_last_weight').replace('bt_hint','bt_weight')
    return rep(setup),rep(probe),labels
def read(x,moving):
    extra=[]
    for doc in x['parts'][0]['plans']:
        if doc.get('diagnostic'):
            extra.append(doc['Plan'][8:])
            del doc['Plan'][8:]
    if moving:
        y=dict(x,labels=[[q,tuple(start) if q=='direct' else start,k,side,i] for q,start,k,side,i in x['labels']])
        data=ch.read(y,lambda mode,start:(mode,'after' if start=='after' else 'init'))
    else:data=ch.read(x)
    for r,d in zip(data,extra,strict=True):
        j=r['chosen'];k=r['first']
        assert k==(r['mode']%100 if r['hit'] else 1)
        p,q=r['ref'][j],r['ref'][1-j]
        lp=p+p//k+d[1-j]
        lq=(k+1)*q+k+d[j]
        assert r['b']<=min(lp,lq),(r,d,lp,lq)
        assert sorted(d)[0]>=0
        yield dict(r,dp=d[j],dq=d[1-j],bound=min(lp,lq),ratio=Fraction(r['b'],r['best']))
def cases():
    for tag,x in t.cases('weighted',jobs,render):
        mov=x['params']['moving']
        yield tag,mov,list(read(x,mov))
def audit():
    groups=defaultdict(list)
    for tag,mov,rs in cases():
        for r in rs:
            r.update(tag=tag)
            groups[mov,r['mode']].append(r)
    for (moving,mode),rs in sorted(groups.items()):
        print('drift' if moving else 'repeat',mode,len(rs),
              *(sum(r[c] for r in rs) for c in ('b','best','hit','turns')),
              max((r['ratio'],r['tag'],r['k'],r['start']) for r in rs),
              max(r['dp'] for r in rs),max(r['dq'] for r in rs),
              [r['b'] for r in rs if r['tag']=='b8-n4096' and r['start']=='after'])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
