"""Counterexample using a heap whose physical identifier survived complete turnover."""
import sys,inspect
from collections import defaultdict
if __package__:from . import heap_guard as g
else:import heap_guard as g
s=g.s
hp=g.hp
t=g.t
NAMES=g.NAMES
jobs=g.jobs
def render(q):
    setup,probe,labels=s.render(q)
    assert probe.count("TRUNCATE t;")==1
    return setup,probe.replace('TRUNCATE t;','DELETE FROM t;\nVACUUM (FREEZE, TRUNCATE TRUE, PARALLEL 0) t;'),labels
def cases():
    for tag,x in t.cases('heap_samefile',jobs,render):
        q=x['params'];z=defaultdict(list);occ={}
        def norm(rows):return [{k:v for k,v in row.items()if k not in ('relfilenode','relallvisible')}for row in rows]
        assert norm(x['after'])==norm(x['physical'])
        old=int(x['physical'][0]['relfilenode']);new=int(x['after'][0]['relfilenode'])
        assert old==new
        for (stage,i,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if k is None:
                r=doc['Plan']
                assert r['kind']==10402 and r['extra'][0]==q['n']
                assert 65536*r['extra'][-2]+r['extra'][-1]==old
                occ[stage]={int(key[1:8]):int(n) for key,n in zip(r['vals'],r['extra'][1:-2],strict=True)}
            else:
                u=hp.d.c.read(doc)
                assert u['n']==1
                if i>=0:z[stage,arm,k].append(u)
        assert occ['before']==occ['stale']
        for k in range(1,9):
            assert occ['before'][k]==q['heap_pages'][k-1] and occ['fresh'][k]==q['changed'][k-1]
        assert len(z)==2*len(s.ARMS)*8 and all(len(rr)==3 and len({(u['path'],u['b'],u['cost'])for u in rr})==1 for rr in z.values())
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(s.guest),globals());guest()
    else:s.report(list(cases()))
