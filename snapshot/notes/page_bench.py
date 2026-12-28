"""Paired server timings on the new tables, no diagnostic logging in measured calls."""
import sys,random,statistics as st
from collections import defaultdict,Counter
if __package__:
    from . import page_transfer as new
else:
    import page_transfer as new
s,t,p=new.s,new.t,new.p
ACTIONS=('generic','custom','prior','unit','chunk','budget')
def jobs():
    for tag,cfg in new.jobs():
        yield tag,dict(cfg,reps=21,warm=3)
def render(cfg):
    load=new.fixture(cfg)+s.install()+p.install(cfg)
    lines=[f"SET random_page_cost = {cfg['rpc']};",new.AUX+r" \gset"]
    labels=[]
    for a in ACTIONS:
        if a in ('generic','custom'):q=s.r.statement(a)
        else:
            step,first=(new.OLD|new.SCHED)[a]
            q="SELECT $2 AS id FROM generate_series(1::bigint,bt_slice('t','t_a','t_by_id',$1,$2,"+step+","+first+"))"
            if a!='prior':q=p.replace(q)
        lines.append('PREPARE q'+a+'(text,bigint) AS '+q+';')
    rnd=random.Random('bench-'+cfg['tag'])
    for rep in range(cfg['reps']+cfg['warm']):
        rows=[(a,k,arg,i) for a in ACTIONS for k,arg,i,n in new.args(cfg) if k!='null']
        rnd.shuffle(rows)
        for a,k,arg,i in rows:
            lines+=["SET plan_cache_mode = force_"+('custom' if a=='custom' else 'generic')+"_plan;",
              f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) EXECUTE q{a}({arg},{i});"]
            labels.append([a,k,rep])
    return load,'\n'.join(lines)+'\n',labels
def cases():
    other={tag:(x,z) for tag,x,z,l in new.cases()}
    def physical(doc):
        return [{k:v for k,v in row.items() if k!='relfilenode'} for row in doc['physical']]
    for tag,x in t.cases('page_bench',jobs,render):
        ref,before=other[tag]
        assert new.AUX in x['probe'] and x['stats']==ref['stats'] and physical(x)==physical(ref)
        cfg=x['params']
        expected={k:n for k,arg,i,n in new.args(cfg)}
        groups=defaultdict(list)
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            name,b,rows=t.metric(doc)
            assert rows==expected[k]
            if rep<cfg['warm']:continue
            assert b==before[k][a],(tag,a,k,b,before[k][a])
            groups[a,k].append((round(doc['Planning Time']*1000),round(doc['Execution Time']*1000)))
        assert len(groups)==len(ACTIONS)*12 and all(len(v)==cfg['reps'] for v in groups.values())
        yield tag,x,groups
def audit():
    xs=list(cases())
    for col in ('planning','execution','combined'):
        values={}
        for tag,x,groups in xs:
            for (a,k),samples in groups.items():
                values[tag,a,k]=st.median(pl if col=='planning' else ex if col=='execution' else pl+ex for pl,ex in samples)
        for a in ACTIONS:
            rows=[(v,tag,k) for (tag,act,k),v in values.items() if act==a]
            ratios=[(v/max(1,min(values[tag,'generic',k],values[tag,'custom',k])),tag,k) for v,tag,k in rows]
            print(col,a,len(rows),sum(r[0] for r in rows),'median',st.median(v for v,tag,k in rows),
                  'p95',sorted(v for v,tag,k in rows)[int(.95*len(rows))],'wins vs custom',sum(v<values[tag,'custom',k] for v,tag,k in rows),
                  'max relative',max(ratios))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
