"""Equivalent predicates for integer ver and deterministic C-collation text code."""
from pathlib import Path
import sys
if __package__:from . import horizon_pair as p
else:import horizon_pair as p
t=p.t
NAMES=p.NAMES
jobs=p.jobs
LOW='code BETWEEN $1 AND $1'
HIGH='ver BETWEEN $2 AND $2'
RANGE='SELECT * FROM acct WHERE '+LOW+' AND '+HIGH
POINT=p.h.SQL
CONDITIONS={'A':POINT,'R':RANGE,'U':'SELECT * FROM acct WHERE '+LOW+' AND ver=$2',
            'V':'SELECT * FROM acct WHERE code=$1 AND '+HIGH}
def render(q):
    setup,probe,labels=p.render(q)
    parts=probe.split('BEGIN;\nSET LOCAL enable_seqscan=off;\n')
    assert len(parts)==1+4*3
    # Keep both horizons initially, then release one and mark the first half.
    anchor=probe.index("ROLLBACK PREPARED :'later';")
    post=probe.index('DROP TABLE :"lab".acct;')
    lines=[probe[:anchor]]
    labels=labels[:labels.index(['catalog',4,'',0])]
    for k in range(3):
        for arm,sql in CONDITIONS.items():
            lines.append('BEGIN;')
            if k>=1:lines.extend(['SET LOCAL enable_seqscan=off;','SET LOCAL enable_indexscan=off;','SET LOCAL enable_indexonlyscan=off;'])
            if k==2:lines.append('SET LOCAL cpu_tuple_cost=1;')
            lines.append('PREPARE z(text,int) AS '+sql+';')
            for j in range(2):
                for key in ('alpha','bravo'):
                    lines.append(f"{p.d.s.vs._EXPLAIN} EXECUTE z('{key}',1);")
                    labels.append([arm,10+k,key,j])
            lines+=['DEALLOCATE z;','ROLLBACK;']
    lines+=[p.PAGES,"ROLLBACK PREPARED :'later';",probe[post:]]
    labels.append(['pages',99,'',0])
    return setup,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('horizon_and',jobs,render):
        for part in x['parts']:
            v=part['v'];obs={};pages=[]
            for (arm,k,key,j),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if arm=='pages':pages.append(z)
                if k in (10,11,12):
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    obs[k,arm,key,j]=path,b,z['Total Cost'],[a['Node Type']for a in t.nodes(z)]
            yield tag,v,obs,pages
def report(xs):
    for tag,v,o,ls in xs[:1]:
        for (k,a,key,j),r in o.items():
            if key=='alpha' and j==1:print(k,a,r)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
