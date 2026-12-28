"""Frozen follow-up matrix. Compare policy and dispatcher cost separately."""
from pathlib import Path
import sys,json
import cases, old, challenge

# Updates of one code, extra rows where ver = 7, timing of ANALYZE,
# real prefix count, key under modification, initial row count.
histories={
'other2':(1130,0,'fresh',1,6,2000),
'tiny2':(65,0,'fresh',1,7,2000),
'short2':(380,0,'fresh',1,7,2000),
'low2':(460,4,'stale',1,7,2000),
'narrow2':(583,0,'fresh',1,7,2000),
'medium2':(726,13,'fresh',1,7,2000),
'wide2':(810,112,'stale',1,7,2000),
'rare2':(1035,3,'fresh',1,7,2000),
'moderate2':(1089,93,'fresh',1,7,2000),
'popular2':(1178,678,'fresh',1,7,2000),
'hidden2':(1180,678,'stale',1,7,2000),
'split2':(1188,601,'drift',64,7,2000),
'other20':(1115,0,'fresh',1,6,20000),
'low20':(523,0,'fresh',1,7,20000),
'tricky20':(621,88,'stale',1,7,20000),
'medium20':(733,11,'stale',1,7,20000),
'wide20':(849,79,'fresh',1,7,20000),
'rare20':(968,0,'fresh',1,7,20000),
'moderate20':(1129,87,'fresh',1,7,20000),
'popular20':(1157,329,'fresh',1,7,20000),
'hidden20':(1164,329,'stale',1,7,20000),
'known20':(1142,2,'fresh',24,7,20000),
'split20':(1176,513,'drift',48,7,20000),
'long20':(1736,9,'stale',1,7,20000),
}
def make(row):
    n,c,state,t,k,rows=row
    sql=challenge.program(n,c,t) if state=='drift' else cases.make(n,c,state,t,k,True)
    if rows==2000:return sql
    # Extra rows have disjoint version numbers, including after updates.
    body=sql.decode()
    body=cases.w.once(body,'FROM generate_series(1, 2000) AS g(i);',
                      f'FROM generate_series(1, {rows}) AS g(i);')
    if "THEN 7 ELSE i END, 'x'" in body:
        body=cases.w.once(body,"THEN 7 ELSE i END, 'x'", "THEN 7 WHEN i>2000 THEN i+100000 ELSE i END, 'x'")
    else:
        body=cases.w.once(body, "40, '0'), i, 'x'", "40, '0'), CASE WHEN i>2000 THEN i+100000 ELSE i END, 'x'")
    return body.encode()
def write(dest):
    d=Path(dest)
    old.write({c+'-pinned-live.sql':make(r) for c,r in histories.items()},d/'kheld')
    test={k:p.read_bytes() for p in (d/'kassertions').glob('*.sql') for k in (p.name,)}
    assert len(test)==19
    old.write(test,d/'kchecks')
    old.write(test,d/'kfastassert')
    mixed={p.name:p.read_bytes() for p in (d/'kstream').glob('*.sql')}
    assert len(mixed)==6
    old.write(mixed,d/'kmixed')
    Path('kheld.json').write_bytes((json.dumps(histories,indent=1)+'\n').encode())
if __name__=='__main__':write(sys.argv[1])
