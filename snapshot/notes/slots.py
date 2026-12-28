"""Predict CTIDs and heap hits on two new relation geometries."""
from pathlib import Path
import sys,json,collections
if __package__:
    from . import runlength
else:
    import runlength
original=runlength.make
def capacity(block,width):
    # MAXALIGN(heap header + int4 + short text with alignment before the
    # version int4 + int4 + short pad) + 4-byte ItemId.
    assert 0<width<126
    stride=8*((24+80+1+width+7)//8)+4
    return (block*1024-24)//stride
def jobs():
    s=next(runlength.jobs())['params']
    for b,n,t,w in [(8,1831,7037,23),(32,1991,9083,37)]:
        d=capacity(b,w)
        for f in (1,d-1,d,d+1,512):
            yield dict(block=b,params=dict(s,n=n,updates=t,padwidth=w,fanout=f,block=b),versions=['base'])
def make(p):
    n,t,w,f=p['n'],p['updates'],p['padwidth'],p['fanout']
    d=capacity(p['block'],w)
    assert 1000<n<=2000 and 1<=f<n
    prior=runlength.FANOUT
    try:
        runlength.FANOUT=(f,)
        setup,probe=original(dict(p,n=2000,updates=11960))
    finally:runlength.FANOUT=prior
    for a,b in [('2001 + pos',f'{n+1} + pos'),('1999+i',f'{n-1}+i'),('2000',str(n)),
                ('11959',str(t-1)),('11960',str(t)),('/70','/'+str(d)),('%70','%'+str(d)),
                ("'x'",f"repeat('x',{w})")]:
        assert a in setup
        setup=setup.replace(a,b)
    prev=2001+f*(11959//f)
    target=n+1+f*((t-1)//f)
    assert probe.count(f'AND ver={prev}')==2
    return setup,probe.replace(f'AND ver={prev}',f'AND ver={target}')
def expected(p):
    n,t,f=p['n'],p['updates'],p['fanout']
    d=capacity(p['block'],p['padwidth'])
    assert n>f+d
    bins=collections.Counter((n+i)//d for i in range(t))
    x=sum(min(f,count) for count in bins.values())
    h=1+len({(n+i)//d for i in range(0,t,f)})
    return d,x,h
def filename(job):
    return 'slots-%02d-%04d.json'%(job['block'],job['params']['fanout'])
def audit(rec,job,strict=True):
    assert rec['args']==job and rec['revision']=='9a96fa1fb5bb'
    assert make(job['params'])==(rec['setup'],rec['probe'])
    d,x,h=expected(job['params'])
    obs=rec['observation']
    assert len(obs)==6
    row=[]
    for k in ('7','8'):
        plan=obs['plan'+k][0]['Plan']
        assert plan['Node Type']=='Index Scan' and plan['Index Name']=='acct_u' and plan['Actual Rows']==1
        total=plan['Shared Hit Blocks']+plan['Shared Read Blocks']
        a,b=obs['pre'+k],obs['post'+k]
        heap,index,other=[y-t for t,y in zip(a[:3],b[:3])]
        prediction=h if k=='7' else 1
        row.append((total,heap,index,other,prediction))
        if strict:
            assert a[3]==b[3]==x and other==0 and total==heap+index and heap==prediction,(job,k,a,b,row)
    print(filename(job),d,x,a[3],*row)
def verify():
    for job in jobs():
        rec=json.loads((runlength.tenant.ROOT/'evidence'/filename(job)).read_bytes())
        audit(rec,job)
if __name__=='__main__':
    if '--guest' in sys.argv:
        runlength.make=make
        runlength.guest_run()
    else:verify()
