"""Replay libpq episodes via EXPLAIN with running custom/generic counters."""
import sys,random
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import prefix_choice as old
else:import prefix_choice as old
t=old.t
NAMES=old.NAMES
def jobs():
    for tag,q in old.jobs():
        yield tag,dict(q,order=q['order'][:2],runs=5)
COUNT="""SELECT json_build_array(json_build_object('Plan',json_build_object(
   'C',custom_plans,'G',generic_plans)))FROM pg_prepared_statements WHERE name='probe';"""
def translate(raw,labels):
    commands=[];out=[];events=iter(labels)
    for line in raw.splitlines():
        if line.startswith('!'):
            commands.append("PREPARE probe(text,bigint) AS "+line[1:]+";")
        elif line.startswith('?'):
            key,ident,n=line[1:].split('|')
            row=next(events);assert int(n)==row[-1] and "'"not in key and ident.lstrip('-').isdigit()
            commands.append(f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe('{key}',{ident});")
            commands.append(COUNT)
            out+=[['plan',*row],['counts',*row]]
        elif line=='#':
            assert next(events)[3]=='check'
        else:commands.append(line)
    assert next(events,None)is None
    return '\n'.join(commands)+'\n',out
def render(q):
    setup,raw,labels=old.render(q)
    return setup,*translate(raw,labels)
def io(z):
    return sum(z.get(scope+' '+op+' Blocks',0)for scope in ('Local','Shared')for op in ('Hit','Read'))
def metric(doc,n):
    top=doc['Plan']
    assert int(top['Actual Rows'])==n
    active=[u for u in t.nodes(top)if u['Actual Loops']>0]
    limited=next((u for u in active if u['Node Type']=='Limit'),None)
    def scans(ns):
        return '+'.join(u.get('Index Name',u['Node Type'])for u in ns if u['Node Type']in ('Seq Scan','Bitmap Heap Scan','Index Scan','Index Only Scan','Bitmap Index Scan','Tid Scan'))
    def filters(ns):
        return sum(u.get('Rows Removed by Filter',0)*u['Actual Loops']for u in ns)
    pre=[u for u in t.nodes(limited)if u['Actual Loops']>0]if limited else []
    return dict(b=io(top),pb=io(doc.get('Planning',{})),cost=top['Total Cost'],
                ms=doc['Execution Time'],p=doc['Planning Time'],
                scans=scans(active),preread=scans(pre),before=io(limited or{}),
                first=limited['Actual Rows']if limited else None,discard=filters(pre),
                tid=sum(u['Actual Rows']for u in pre if u['Node Type']=='Bitmap Index Scan'))
def cases(script='budget_trace',jobs=jobs,render=render):
    for tag,x in t.cases(script,jobs,render):
        d=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            labels=x['labels']
            for j in range(0,len(labels),2):
                typ,mode,k,i,kind,n=labels[j]
                assert typ=='plan'and labels[j+1]==['counts',mode,k,i,kind,n]
                doc,cc=part['plans'][j:j+2]
                z=metric(doc,n)
                rows=d[v,mode,k,i]
                clock=cc['Plan']
                assert clock['C']+clock['G']==len(rows)+1
                cp=clock['C']-(rows[-1]['C']if rows else 0)
                assert cp in (0,1) and (mode=='auto'or cp==(mode=='custom'))
                z.update(clock,generic=not cp,key=kind,n=n)
                rows.append(z)
        yield tag,x,d
def report(xs):
    for v in NAMES:
        for mode in ('custom','generic','auto'):
            for k in old.s.QUERIES:
                rows=[r for _,_,d in xs for r in d[v,mode,k,0]]
                z=Counter((r['key'],r['generic'],r['scans'])for r in rows)
                print(v,mode,k,int(sum(r['b']for r in rows)),z.most_common(5))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
