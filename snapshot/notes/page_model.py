"""Recheck transition counts, logical buffer runs and the saturation bound."""
from pathlib import Path
import math,json,collections
from fractions import Fraction
import runlength as r, slots
def check():
    total=collections.Counter()
    endpoints={}
    for suite in (r,slots):
        for job in suite.jobs():
            p=job['params']
            f,n,t=p['fanout'],p['n'],p['updates']
            name=slots.filename(job) if suite is slots else f'runs-{f:04d}.json'
            data=json.loads((r.tenant.ROOT/'evidence'/name).read_bytes())
            suite.audit(data,job)
            cap=slots.capacity(job['block'],p.get('padwidth',1))
            rows=collections.Counter(s//cap for s in range(n,n+t))
            assert min(rows)>0 and sum(rows.values())==t
            cross=sum(min(x,f) for x in rows.values())
            visits=1+len({(n+i)//cap for i in range(0,t,f)})
            if f>=cap:
                assert visits==1+math.ceil(t/f) and cross==t
            o=data['observation']
            got=o['post7'][0]-o['pre7'][0]
            assert got==visits and cross==o['post7'][3]
            if suite is r and f>=cap:endpoints[f]=got
            total.update(loads=1,updates=t,original=n,probes=2)
            for k in ('7','8'):
                a,b=o['pre'+k],o['post'+k]
                total.update(heap=b[0]-a[0],index=b[1]-a[1])
    print(dict(total))
    assert dict(total)==dict(loads=19,updates=188240,original=37110,probes=38,heap=1850,index=95)
    assert endpoints[70]==172 and endpoints[1999]==7
    a,b=min(endpoints.values()),max(endpoints.values())
    print('minimax multiplicative error for one positive estimate',math.sqrt(b/a))
    print('best integer (error,estimate)',min((max(Fraction(x,a),Fraction(b,x)),x) for x in range(a,b+1)))
if __name__=='__main__':check()
