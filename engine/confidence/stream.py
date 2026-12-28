"""Replay interleaved bindings of one generic plan; use no private traces."""
import json,sys,statistics as st,csv,math
from pathlib import Path
from evidence import require,digest
def inputs(dest):
    import cases,challenge,old
    source=Path('stream.sql').read_text()
    recipes={'rare':(1134,0,'fresh'),'dual':(1134,0,'fresh'),'moderate':(792,0,'fresh'),
             'stale':(1134,501,'stale'),'popular':(1134,501,'fresh')}
    items={}
    for c,v in recipes.items():
        t=cases.make(*v).decode()
        if c=='dual':
            more="""SELECT dblink_exec('writer',$w$DO $$
BEGIN
  FOR i IN 1..1043 LOOP
    UPDATE acct SET ver=7000+i WHERE ver=CASE WHEN i=1 THEN 11 ELSE 6999+i END
        AND code='account-code-with-long-name-0000000000000000000000000000000000000011';
    IF NOT FOUND THEN RAISE EXCEPTION 'second hot key'; END IF;
  END LOOP;
END$$;$w$);
"""
            t=t.replace(cases.w.PREP,more+cases.w.PREP,1)
        items[c]=t
    items['split']=challenge.program(1134,509,64).decode().replace(Path('lifecycle.sql').read_text(),'')
    old.write({k+'-pinned-live.sql':cases.w.once(v,cases.timing.BLOCK,source.replace('HOT_KEYS','7,11' if k=='dual' else '7')).encode() for k,v in items.items()},dest)
def run(root,out,stage='kstream'):
    d=Path(root)/'results'/stage
    raw=(d/'schedule.json').read_bytes()
    require(digest(raw)==(d/'complete').read_text().strip(),'incomplete')
    s=json.loads(raw)
    values={}
    for i,job in enumerate(s['queue']):
        c,arm,b,rep=job
        r=json.loads((d/f'{i:04d}.json').read_bytes())
        steps=r['catalog']['steps']['stream']
        seq=steps['batches']
        require(steps['n']==400 and steps['before']==2 and steps['after']==7602,job)
        expected=([7,11,12,13,14,15,16,17][:int(c[3:])] if stage=='kmany' else [7,11] if c=='dual' else [7])
        require(steps['hot']==expected,job)
        require([v['pct'] for v in seq]==[0,5,10,25,50,100,100,50,25,10,5,0,10,25,0,100,5,50],job)
        for v in seq:
            require(v['us']>0 and math.isfinite(v['us']) and v['u']+v['v']>=400,job)
            if b=='native' or v['pct']==0:require(v['u']==400 and v['v']==0,(job,v))
        for pct in (0,5,10,25,50,100):
            batch=[v for v in seq if v['pct']==pct]
            t=st.mean(v['us'] for v in batch)
            u=sum(v['u'] for v in batch)
            values.setdefault((c,pct,b),[]).append((t,1-u/1200))
    with (Path(out)/('stream.csv' if stage=='kstream' else stage+'.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','pct','build','us','bypass_U_pct'])
        for (c,pct,b),a in sorted(values.items()):
            require(len(a)==s['reps'],c)
            writer.writerow([c,pct,b,st.median(x[0] for x in a),100*st.median(x[1] for x in a)])
    for p in (0,5,10,25,50,100):
        print(p,[(b,round(st.mean(st.median(x[0] for x in v) for (c,y,z),v in values.items() if z==b and y==p),3)) for b in s['builds']])
if __name__=='__main__':
    if len(sys.argv)==2:inputs(sys.argv[1])
    else:run(*sys.argv[1:])
