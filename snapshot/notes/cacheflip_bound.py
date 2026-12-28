"""Replay long cache histories from independent controls, Python stdlib only."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
import gzip
import json
from pathlib import Path
from statistics import median

if __package__:
    from . import cacheflip_math as rule
else:
    import cacheflip_math as rule

ROOT=Path(__file__).resolve().parents[1]/'evidence'
C,G,A=rule.C,rule.G,rule.A
VERSIONS=('base','btedgeonly','btmatch','btvisits')


@dataclass
class Cell:
    tag: str
    v: str
    tail: str
    head: str
    keys: tuple
    custom: dict
    generic: int
    times: dict
    ncustom: int
    margin: F
    cut: F

    def med(self,mode,start=5):
        return median(sum(r[start:]) for r in self.times[mode])/1000


def load(path):
    with gzip.open(path) as f:
        return json.load(f)


def cost(doc):
    p=doc['Plan']
    def route(u):
        return (u['Node Type'],u.get('Index Name'),
                tuple(route(c) for c in u.get('Plans',[])))
    return round(100*p['Total Cost']),route(p)


def insert(control,label,doc):
    kind,arm,k,i=label
    if arm=='native' and i>=0:
        value=cost(doc)
        assert control.setdefault((kind,k),value)==value


def panel(kind):
    for path in sorted(ROOT.glob('cacheflip_'+kind+'-*.json.gz')):
        x=load(path)
        tag=x['params']['tag']
        plans=defaultdict(dict)
        if kind=='anchor':
            ref=load(ROOT/('cacheflip_ref-'+tag+'.json.gz'))
            assert all(x[j]==ref[j]for j in ('setup','stats','aux','bins'))
            for part in ref['parts']:
                for label,doc in zip(ref['labels'],part['plans'],strict=True):
                    insert(plans[part['v']],label,doc)
        cells={}
        for part in x['parts']:
            v=part['v']
            trace=defaultdict(list)
            wire=defaultdict(list)
            obs=defaultdict(list)
            for label,doc in zip(x['labels'],part['plans'],strict=True):
                key=label[0]
                if key=='wire':
                    _,i,t,h,m,j,k=label
                    if i<0:continue
                    p=doc['Plan']
                    if j:
                        assert j==len(wire[t,h,m,i])+1
                        wire[t,h,m,i].append((k,p['ns']))
                    else:
                        obs[t,h,m,i]=p['C'],p['G']
                elif key in ('trace','counter'):
                    _,j,t,h,k=label
                    if key=='trace':
                        trace[t,h].append((k,cost(doc)))
                    else:
                        p=doc['Plan']
                        trace[t,h][-1]+=(p['C'],p['G'])
                elif key=='custom' or kind!='anchor':
                    insert(plans[v],label,doc)
            u=plans[v]
            custom={k:u['custom',k][0]for k in range(1,9)}
            generic,={u['generic',k][0]for k in range(1,9)}
            assert len(trace)==6 and len(wire)==54
            if tag==WITNESS:
                assert u['custom',8][1][:2]==('Index Scan','t_by_id')
                for k in range(1,9):
                    assert u['generic',k]==(26456,('Bitmap Heap Scan',None,
                                              (('Bitmap Index Scan','t_a',()),)))
            for (t,h),rr in trace.items():
                keys=tuple(z[0]for z in rr)
                seq,bounds=rule.simulate(A,keys,custom,generic)
                assert len(seq)==42
                total=0
                for pos,((k,p,cc,gg),action) in enumerate(zip(rr,seq,strict=True),1):
                    total+=action=='C'
                    assert (total,pos-total)==(cc,gg)
                    assert u['custom'if action=='C'else'generic',k]==p
                cut=min(F(generic*n-sum(custom[k]for k in keys[:n]),100*n)
                        for n in range(5,42))
                assert (cut<5)==('G'in seq)
                obj=Cell(tag,v,t,h,keys,custom,generic,defaultdict(list),total,
                         min(abs(5-b)for b in bounds),cut)
                cell=cells.setdefault((v,t,h),obj)
                assert cell.keys==keys and cell.ncustom==total
                for mode in (C,G,A):
                    calls,_=rule.simulate(mode,keys,custom,generic)
                    for i in range(3):
                        order,ns=zip(*wire[t,h,mode,i])
                        assert order==keys and obs[t,h,mode,i]==(calls.count('C'),calls.count('G'))
                        cell.times[mode].append(ns)
        assert len(cells)==24
        for c in cells.values():
            assert all(len(rr)==6 for rr in c.times.values())
            yield c



WITNESS='flip-b8-d1-x1'


def minimax(rich_c,rich_g,cheap_c,cheap_g):
    """Fixed two-action matrix. p is the probability of choosing G."""
    a=F(rich_g,rich_c)-1
    b=F(cheap_c,cheap_g)-1
    assert min(a,b)>0
    return tuple(round(float(z),6)for z in (1+min(a,b),1+a*b/(a+b),b/(a+b)))


def bound(rows):
    for version in VERSIONS:
        r,c=[next(x for x in rows if x.tag==WITNESS and x.v==version and
                  x.head=='high' and x.tail==t) for t in ('rich','cheap')]
        assert r.keys[:10]==c.keys[:10]==(8,)*5+(1,)*5
        assert r.custom==c.custom and r.generic==c.generic
        assert max(r.custom.values())==r.custom[8] and r.custom[8]-r.custom[1]>40
        assert r.cut==c.cut==F(r.generic-r.custom[8],100)<0
        assert r.ncustom==c.ncustom==5
        print(version, 'custom 8 and 1, generic, threshold',r.custom[8],r.custom[1],r.generic,float(r.cut))
        for start in (5,0):
            samples=[[sum(v[start:])for v in cell.times[m]]
                     for cell in (r,c) for m in (C,A)]
            assert all(len(s)==6 for s in samples)
            twice=[sum(sorted(s)[2:4]) for s in samples]
            print('remaining',42-start,[t/2000 for t in twice],minimax(*twice))
            if start==5:
                lo=[f(s)for f,s in zip((max,min,min,max),samples)]
                print('sample envelope',[t/1000 for t in lo],minimax(*lo))
                print('warm G suffix',r.med(G),c.med(G))
        # Check the binding multiplicities used in fixed_routes below.
        y=tuple(r.keys[5:])
        assert Counter(y)==Counter({1:5,5:4,6:4,7:8,8:16})
        assert Counter(c.keys[5:])==Counter({1:21,2:8,3:4,4:4})


def fixed_routes(rows):
    """Separate proxy: fixed generic BA vs I using EXPLAIN execution only."""
    data=load(ROOT/('cacheflip_test-'+WITNESS+'.json.gz'))
    for version in VERSIONS:
        times=defaultdict(list)
        for part in data['parts']:
            if part['v']!=version:
                continue
            for key,doc in zip(data['labels'],part['plans'],strict=True):
                if key[0]!='generic' or key[3]!=0 or key[1] not in ('native','i'):
                    continue
                _,arm,k,_=key
                if arm=='i':
                    assert cost(doc)[1][:2]==('Index Scan','t_by_id')
                times[arm,k].append(round(1000*doc['Execution Time']))
        assert len(times)==16 and all(len(t)==2 for t in times.values())
        twice=[]
        for tail in ('rich','cheap'):
            cell=next(r for r in rows if r.tag==WITNESS and r.v==version and
                      r.head=='high' and r.tail==tail)
            for arm in ('i','native'):
                twice.append(sum(sum(times[arm,k])for k in cell.keys[5:]))
        print('I BA',version,[v/2 for v in twice],minimax(*twice))


def same_suffix(rows):
    for v in VERSIONS:
        low,high=[next(r for r in rows if r.tag=='flip-b8-d2-x0' and
                       r.v==v and r.head==h and r.tail=='even') for h in ('low','high')]
        assert low.keys[:10]==high.keys[:10][::-1]
        assert low.keys[10:]==high.keys[10:]
        assert low.generic==high.generic and low.custom==high.custom
        print('same suffix',v,low.ncustom,high.ncustom,float(low.cut),float(high.cut),
              low.med(A,10),high.med(A,10))


def report(rows,loads):
    assert len(rows)==loads*24
    print('tables',loads,'histories',len(rows),'trace steps',len(rows)*2*42,
          'wire sessions',len(rows)*6*3)
    for v in VERSIONS:
        g=[r for r in rows if r.v==v]
        print(v,'5 custom',sum(r.ncustom==5 for r in g),
              'late',sum(5<r.ncustom<42 for r in g),
              '42 custom',sum(r.ncustom==42 for r in g),
              'G',sum(42-r.ncustom for r in g),
              'min gap',min(r.margin for r in g))
    print('minimum',min((r.margin,r.tag,r.v,r.tail,r.head) for r in rows))
    assert min(r.margin for r in rows)>F(1,100)


def main():
    report(list(panel('anchor')),8)
    rows=list(panel('test'))
    report(rows,15)
    bound(rows)
    fixed_routes(rows)
    same_suffix(rows)


if __name__=='__main__':
    main()
