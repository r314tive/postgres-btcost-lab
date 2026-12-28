"""Offline: exact silence model and measured C queries. No database connection."""
from fractions import Fraction as F
import gzip
import json
from pathlib import Path
from statistics import median

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'


def rows(series,tag):
    fn, = EVIDENCE.glob(f'tail_{series}-{tag}-*.json.gz')
    with gzip.open(fn,'rt',encoding='utf8') as file:
        data = json.load(file,parse_float=F)
    for label,doc in zip(data['labels'],data['parts'][0]['plans'],strict=True):
        if label[3] != 'check':
            yield label,doc


def record(tag):
    exp = {}
    for (name,arm,rep,pos,k,n),doc in rows('eval',tag):
        if (name,pos,k) != ('warm_cut',5,'C'):
            continue
        p = doc['Plan']
        assert p['Actual Rows'] == n == p['Shared Read Blocks'] == 0
        exp.setdefault(arm,[]).append((p,1000*doc['Execution Time']))
    def unique(arm,key):
        x, = {p[key] for p,e in exp[arm]}
        return x
    assert all(len(rr)==5 for rr in exp.values())
    assert unique('work','Second TIDs') == unique('work','Shared Hit Blocks') == 0
    assert unique('work','Finished') == 1
    assert unique('i','Index Name') == 't_by_id'
    assert unique('a','Index Name') == 't_a'
    print(tag,'groups, searches I, B(A), B(I), work preparation:',
          unique('work','Groups'),unique('i','Index Searches'),
          unique('a','Shared Hit Blocks'),unique('i','Shared Hit Blocks'),unique('work','Probe blocks'))
    print('  E medians A / I (us):',*(median(e for p,e in exp[arm]) for arm in ('a','i')))
    client = {}
    for (name,arm,rep,pos,k,n),doc in rows('recheck',tag):
        if (name,pos,k) == ('warm_cut',5,'C'):
            assert n == doc['Plan']['n'] == 0
            client.setdefault(arm,[]).append(F(doc['Plan']['ns'],1000))
    assert all(len(rr)==5 for rr in client.values())
    print('  client median per call packed / work / physical (us):',
          *(float(median(client[arm])) for arm in ('packed','work','physical')))


def ratio(a,x,t,rho,paid=0):
    """Cold length x, cutoff t includes all progress on I. Prior other work = paid."""
    cost = (1+rho)*x if x<=t else a+t
    return F(paid+cost,min(a,x))


def distribution(a,rho):
    """Compute a lower bound and a matching random cutoff. a>=2, 0<=rho<=1."""
    theta = 1+rho
    if theta >= F(2*a-1,a):
        return theta,[F(0)]*(a-1)+[F(1)]
    g,total = [],F(0)
    for x in range(1,a):
        g.append((x+total)/(a-1-rho*x))
        total += g[-1]
    d = (a-1-a*rho)/(a+total)
    cdf = [F(0)]+[d*t for t in g]+[F(1)]
    return theta+d,[v-u for u,v in zip(cdf,cdf[1:])]


def verify(a,rho):
    r,p = distribution(a,rho)
    assert min(p)>=0 and sum(p)==1
    risks = [sum(w*ratio(a,x,t,rho) for t,w in enumerate(p)) for x in range(1,a+1)]
    assert r == max(risks)
    if not rho:
        assert r == 1/(1-F(a-1,a)**a)
    if rho == 1:
        assert r == 2
    return r


def conditional(a,p,ell,paid):
    """Exact randomized optimum when a silent probe is replayed with rho=1."""
    low = p+ell
    stop = F(paid+p+a,min(a,low))
    bound = min(stop,2+F(paid,low)) if low<a else stop
    t = p if p+2*ell>=a else a-1
    assert t >= p
    assert max(ratio(a,x,t,F(1),paid) for x in range(low,max(low,t+1,a)+1)) == bound
    return bound


def main():
    for tag in ('cost02','cost08'):
        record(tag)
    for a in range(2,18):
        for j in range(9):
            verify(a,F(j,8))
        for p in range(a+3):
            for ell in range(1,a+2):
                conditional(a,p,ell,3)
    print('optimal randomized ratios a=100:',[(float(r),float(verify(100,r))) for r in map(F,['0','1/2','1'])])
    a,p,ell,h = 100,95,1,F(1,10)
    for rho in map(F,['0','15/16','1']):
        gain = h*max(0,a-rho*(p+ell))-ell
        print('rho, net gain of one more step:',rho,gain)


if __name__ == '__main__':
    main()
