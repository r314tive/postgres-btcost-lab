"""Finite-population cache bounds. Offline, standard library only.

Run with python3 -B notes/cache_bound.py [probe_us [fixed_us]].
Reported costs are microseconds. The partial-residency curve is hypothetical.
"""
from fractions import Fraction as F
import gzip
import json
from math import comb
from pathlib import Path
from statistics import median
import sys

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
TAG = 'c08-b32-w939-k1-n31229-hash'
K = 16


def read(suite):
    with gzip.open(EVIDENCE / f'clock_{suite}-{TAG}.json.gz', 'rt', encoding='utf8') as f:
        return json.load(f, parse_float=F)


def rows(source):
    base, = [p for p in source['parts'] if p['v'] == 'base']
    return zip(source['labels'], base['plans'], strict=True)


def measurements():
    hold = read('hold')
    heap, = [r for r in hold['physical'] if r['relname'] == 't']
    n = heap['relpages']
    assert heap['bytes'] == n * 32768
    bi = [d['Plan'] for (mem,key,arm,i,pos,count), d in rows(hold)
          if (mem,key,arm) == (16384,'empty','bi') and i >= 0]
    assert len(bi) == 11
    h, = {p['Exact Heap Blocks'] for p in bi}
    assert (n,h) == (1562,1454)
    for p in bi:
        assert p['Lossy Heap Blocks'] == p['Actual Rows'] == 0
        assert p['Rows Removed by Filter'] == 3871
        assert p['Plans'][0]['Index Name'] == 't_by_id'
    for suite in ('shift','dry'):
        x = read(suite)
        assert x['setup'] == hold['setup']
        assert next(r['relpages'] for r in x['physical'] if r['relname']=='t') == n
        times = [[[] for _ in range(4)] for _ in range(2)]
        for (key,arm,rep,pos,step,count), d in rows(x):
            if key != 'empty' or step < 0:
                continue
            idx = ('native','transfer').index(arm)
            p = d['Plan']
            assert count == p['Actual Rows'] == 0
            assert d['Planning']['Shared Read Blocks'] == (26 if suite=='shift' and step==0 else 0)
            assert p['Shared Read Blocks'] == ((10,1459)[idx] if step==0 else 0)
            if step:
                assert p['Shared Hit Blocks'] == (11,h+6)[idx]
            if idx:
                assert p['Index Name'] == 't_by_id' and p['Rows Removed by Filter'] == 3871
            else:
                assert p['Exact Heap Blocks'] == p['Lossy Heap Blocks'] == 0
                node, = p['Plans']
                assert node['Node Type'] == 'BitmapAnd'
                assert [z['Index Name'] for z in node['Plans']] == ['t_by_id','t_a']
            us = 1000*(d['Planning Time'] + d['Execution Time'])
            assert us == int(us)
            times[idx][step].append(int(us))
        assert all(len(t) == 3 for path in times for t in path)
        costs = tuple(median(sum(path[1:],[])) for path in times) + tuple(median(path[0]) for path in times)
        print(suite, 'IA/I warm, IA/I first', costs, 'step medians', [list(map(median,t)) for t in times])
        yield suite,n,h,costs


def prob(n,k,m,x):
    if not 0 <= x <= k:
        return F(0)
    return F(comb(m,x)*comb(n-m,k-x),comb(n,k))


def upper(n,k,x,alpha=F(1,20)):
    """One-sided upper confidence limit for total missing pages."""
    lo,hi = 0,n
    while lo < hi:
        m = (lo+hi+1)//2
        if sum(prob(n,k,m,i) for i in range(x+1)) >= alpha:
            lo = m
        else:
            hi = m-1
    return lo


def interval(n,h,k,x,alpha=None):
    """Bounds for missing pages of the query. Alpha applies to EACH tail."""
    assert 0 <= x <= k <= n and 0 <= h <= n
    lo,hi = (x,n-k+x) if alpha is None else (n-upper(n,k,k-x,alpha),upper(n,k,x,alpha))
    return max(0,lo-(n-h)),min(h,hi)


def sampling(n,h):
    assert all(interval(n,h,K,x) == (0,h) for x in range(K+1))
    print('one-sided 95% limits', {x:interval(n,h,K,x,F(1,20)) for x in (0,1,3,4,16)})
    for m in (4,13,n-h):
        need = next(k for k in range(1,n+1) if prob(n,k,m,0) < F(1,20))
        print('missing',m,'P(all hit)',float(prob(n,K,m,0)),'minimum k for <5%',need)


def losses(h,costs,ratio):
    """Loss of IA and of I at each possible number of query misses."""
    wn,wi,cn,ci = costs
    left,right = [],[]
    for s in range(h+1):
        a,b = (h-s)*wn+s*cn, (h-s)*wi+s*ci
        unit = min(a,b) if ratio else h
        left.append(F(max(0,a-b),unit))
        right.append(F(max(0,b-a),unit))
    assert all(z>=y for z,y in zip(left,left[1:]))
    assert all(z<=y for z,y in zip(right,right[1:]))
    return left,right


def certify(n,h,k,left,right):
    """Exact minimax on these inputs. Assert a lower bound and attain it.

    A lookup table p[x] is the chance of I given x sampled misses. For the
    certificate only p[0],p[1] can be positive. The lower bound holds for
    every randomized lookup table. This is not a universal two-bin theorem.
    """
    d = n-h
    p0 = [prob(n,k,m,0) for m in range(n+1)]
    p1 = [prob(n,k,m,1) for m in range(n+1)]
    a = left[0]
    weighted,mstar = max((right[m]*p0[m],m) for m in range(d,h+1))
    # MLR lower bound from (d,0) and (mstar,mstar) for (M,s).
    for x in range(k+1):
        assert prob(n,k,mstar,x)*p0[d] >= prob(n,k,d,x)*p0[mstar]
    v = a*weighted/(a*p0[d]+weighted)
    z0,z1 = a/(a*p0[d]+weighted), F(0)
    if mstar == d:
        # Keep the average choice at M=d fixed. Solve affine inequalities
        # on z1, imposing z0 = initial_z0 - z1*P_d(1)/P_d(0).
        slope = p1[d]/p0[d]
        lo,hi = F(0),F(1)
        for m in range(n+1):
            t,r = z0*p0[m],p1[m]-slope*p0[m]
            w,c = left[max(0,m-d)],right[min(h,m)]
            for offset,coef in ((w*(1-t),-w*r),(c*t,c*r)):
                if coef < 0:
                    lo = max(lo,(v-offset)/coef)
                elif coef > 0:
                    hi = min(hi,(v-offset)/coef)
                else:
                    assert offset <= v
        assert lo <= hi
        z1 = (lo+hi)/2
        z0 -= slope*z1
    assert 0 <= z1 <= z0 <= 1
    worst = F(0)
    for m in range(n+1):
        p = z0*p0[m]+z1*p1[m]
        worst = max(worst,left[max(0,m-d)]*(1-p),right[min(h,m)]*p)
    assert worst == v
    return v,z0,z1,mstar


def deterministic(n,h,left,right):
    # A deterministic count-only rule choosing I at any one x is exposed.
    worst = [max((prob(n,K,m,x)*right[min(h,m)],m) for m in range(n+1)) for x in range(K+1)]
    assert min(worst)[0] > left[0]
    print('always IA',float(left[0]),'minimum one-bin witness',float(min(worst)[0]),
          'x=0 witness',float(worst[0][0]),'at M=',worst[0][1])


def binary(n,h,left,right):
    """Additional promise: every page of the query is resident or all are missing."""
    a,b = left[0],right[h]
    warm = [a*prob(n,K,n-h,x) for x in range(K+1)]
    cold = [b*prob(n,K,h,x) for x in range(K+1)]
    assert all(warm[i]*cold[i+1] > warm[i+1]*cold[i] for i in range(K))
    u,v = sum(warm[7:]),sum(cold[:7])
    p = (u-v)/(warm[7]+cold[7])
    assert 0 < p < 1 and u-p*warm[7] == v+p*cold[7]
    pure,cut = min((max(u,v),6),(max(u-warm[7],v+cold[7]),7))
    assert min(warm[:7]+cold[8:]) > pure
    print('all-or-none only: cut, pure, P(I|7), randomized',cut,float(pure),float(p),float(u-p*warm[7]))


def stopping(n,h,left,right,res,probe,fixed):
    """Same decision distribution, but first draw the coin, then stop early."""
    value,z0,z1,_ = res[K]
    baseline = res[0][0]
    critical,worst = [],[]
    for m in range(n+1):
        p = z0*prob(n,K,m,0)+z1*prob(n,K,m,1)
        loss = max(left[max(0,m-(n-h))]*(1-p),right[min(h,m)]*p)
        count = sum(z0*prob(n,j,m,0)+z1*prob(n,j,m,1) for j in range(K))
        assert 0 < count <= K*z0
        critical.append(((baseline-loss-fixed*z0)/count,m))
        worst.append(loss+fixed*z0+probe*count)
    limit,m = min(critical)
    print('early stop: max E[count], break-even us/probe, critical M, risk incl. probe',
          float(K*z0),float(limit),m,float(max(worst)))


def entry_price(n,h,left,right,k):
    """Sharp per-check break-even price for arbitrary stopping up to k, no fixed fee."""
    d = n-h
    a,b = left[0],right[h]
    base = a*b/(a+b)
    prior_i = a/(a+b)
    tv = F(h-d,n)
    price = base*tv
    # Bayes gain at a balanced observation prefix. A nonbalanced prefix
    # cannot cross to the other side in one step and gives zero gain.
    assert 0 < k <= d < h and n > 2*k
    for j in range(k):
        for x in range(j+1):
            # Weight of any given ordered history, divided by its common
            # combinatorial factor. Pairs are warm and cold probabilities.
            w,c = prob(n,j,d,x),prob(n,j,h,x)
            mw,mc = F(d-x,n-j),F(h-x,n-j)
            gain = base*(min(w,c)-min(w*mw,c*mc)-min(w*(1-mw),c*(1-mc)))
            gain /= (b*w+a*c)/(a+b)
            expect = base*F(h-d,n-j) if 2*x == j else 0
            assert gain == expect and gain <= (2 if j else 1)*price
    # Sample once with probability eta, choose I on a hit. Unconditionally
    # choose I without sampling with probability prior_i*(1-eta*tv)-eta*d/n.
    eta = min(prior_i/(prior_i*tv+F(d,n)),(1-prior_i)/(F(h,n)-prior_i*tv))
    for m in range(n+1):
        a0,b0 = left[max(0,m-d)],right[min(h,m)]
        slope = F(h-m,n)-prior_i*tv
        for offset,coef in ((a0*(1-prior_i),-a0*slope),(b0*prior_i,b0*slope)):
            assert offset <= base
            if coef+price > 0:
                eta = min(eta,(base-offset)/(coef+price))
    no_test_i = prior_i*(1-eta*tv)-eta*F(d,n)
    assert 0 < eta < 1 and 0 <= no_test_i <= 1-eta
    worst = F(0)
    for m in range(n+1):
        p = no_test_i+eta*F(n-m,n)
        worst = max(worst,left[max(0,m-d)]*(1-p),right[min(h,m)]*p)
    assert worst == base-eta*price
    print('adaptive break-even us/lookup, eta, unconditional I w/o test, gross gain',
          *(float(v) for v in (price,eta,no_test_i,eta*price)))


def main(probe=F(0),fixed=F(0)):
    assert min(probe,fixed) >= 0
    for suite,n,h,costs in measurements():
        if suite == 'shift':
            sampling(n,h)
        wn,wi,cn,ci = costs
        prior = F(wn-wi,wn-wi+ci-cn)
        print('first fraction crossover',float(prior),'hypothetical page crossover',float(h*prior))
        for ratio in (False,True):
            print('relative excess' if ratio else 'absolute excess (us)')
            left,right = losses(h,costs,ratio)
            deterministic(n,h,left,right)
            binary(n,h,left,right)
            result = [certify(n,h,k,left,right) for k in range(K+1)]
            for k in (0,1,14,15,16):
                v,z0,z1,m = result[k]
                print(k,'risk, P(I|0), P(I|1), M*', *(f'{float(u):.9f}' for u in (v,z0,z1)),m)
            if ratio:
                continue
            stopping(n,h,left,right,result,probe,fixed)
            entry_price(n,h,left,right,K)
            values = [r[0] for r in result]
            gains = [u-v for u,v in zip(values,values[1:])]
            assert gains == sorted(gains,reverse=True)
            print('marginal gains (us)',*(f'{float(v):.6f}' for v in gains))
            print('gross value of 16 vs 0 (us)',float(values[0]-values[-1]))
            price,best = min((v+(fixed+k*probe if k else 0),k) for k,v in enumerate(values))
            print('best fixed k, total worst regret (us)',best,float(price))
        other = losses(h,(wn,wi,wn,ci),False)
        print('sensitivity: constant IA, crossover, risk',h*(wn-wi)/(ci-wi),
              float(certify(n,h,K,*other)[0]))


if __name__ == '__main__':
    main(*map(F,sys.argv[1:]))
