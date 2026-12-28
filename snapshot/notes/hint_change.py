"""Known distribution drift with and without a change of SQL parameters."""
import sys
from fractions import Fraction
if __package__:
    from . import cache_hint as ch
else:
    import cache_hint as ch
t=ch.t
def jobs():
    for b in (8,32):
        for n in (256,4096):
            tag=f'b{b}-n{n}'
            yield tag,ch.params(dict(block=b,n=n,tag=tag))
def render(p):
    n=p['n']
    load="""CREATE TABLE t(n integer) WITH (autovacuum_enabled=false);
INSERT INTO t VALUES (0);
ANALYZE t;
"""+ch.install(p)
    lines=['SET plan_cache_mode=force_generic_plan;','ALTER TABLE t RENAME TO unrelated;']
    labels=[]
    for mode in range(5):
        lines+=[rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN pad SET STORAGE PLAIN;
INSERT INTO t SELECT CASE WHEN i=1 THEN 7 WHEN i=2 THEN 8 ELSE i+100 END,1,'x',repeat('z',980) FROM generate_series(1,{n}) i;
INSERT INTO t SELECT 7,1,'y',repeat('z',980) FROM generate_series(1,{n*4}) i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (ANALYZE) t;
"""]
        keys={'X':"'x',7",'Y':"'x',8"}
        ch.control(lines,labels,keys,[mode,'init'])
        lines+=[ch.hint(0,0),r"EXECUTE learn('x',7) \g /dev/null",'DEALLOCATE learn;',ch.hint(mode,mode+1)]
        ch.play(lines,labels,mode,'init','XXX',keys)
        ch.play(lines,labels,mode,'param','YY',keys)
        lines+=['INSERT INTO unrelated VALUES (1);','DELETE FROM unrelated WHERE n=1;']
        ch.play(lines,labels,mode,'noise','XX',keys)
        lines+=["UPDATE t SET id=9 WHERE id=7 AND a='y';","VACUUM (INDEX_CLEANUP ON, ANALYZE) t;"]
        ch.control(lines,labels,keys,[mode,'after'])
        ch.play(lines,labels,mode,'after','XXXX',keys)
        lines+=['DEALLOCATE learn;','DROP TABLE t;']
    lines+=['ALTER TABLE unrelated RENAME TO t;']
    return load,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('hint_change',jobs,render):
        y=dict(x,labels=[[q,tuple(start) if q=='direct' else start,k,side,i] for q,start,k,side,i in x['labels']])
        yield tag,list(ch.read(y,lambda mode,start:(mode,'after' if start=='after' else 'init')))
def audit():
    for tag,rs in cases():
        print(tag,{s:next(r['ref']for r in rs if r['start']==s)for s in ('init','param','after')})
        for mode in range(5):
            zs=[r for r in rs if r['mode']==mode]
            assert len(zs)==11
            print(mode,[(q,[(r['b'],r['hit']) for r in zs if r['start']==q]) for q in ('init','param','noise','after')],
                  'max',max(Fraction(r['b'],r['best'])for r in zs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
