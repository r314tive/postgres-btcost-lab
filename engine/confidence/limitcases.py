"""After discovering the cost of scanning many empty prefixes, vary location and count."""
from pathlib import Path
import sys,json
import cases,outcomes,old,spread
w=cases.w
matrix={
 'single4':(4000,1,False,1105),
 'single28':(28000,1,False,1179),
 'narrow4':(4000,3,False,1116),
 'small28':(28000,4,False,1113),
 'several4':(4000,29,False,1152),
 'several28':(28000,21,False,1181),
 'high4':(4000,640,False,1146),
 'high28':(28000,713,False,1176),
 'top28':(28000,3419,False,1163),
 'current28':(28000,3419,True,1163),
 'short28':(28000,1,False,524),
 'other28':(28000,1,False,1100,0,6),
}

def many(n):
    keys=[7,11,12,13,14,15,16,17][:n]
    text=cases.make(1162,0,'fresh').decode()
    extra=''
    for k in keys[1:]:
        base=k*2000
        extra+=f"""SELECT dblink_exec('writer',$w$DO $$
BEGIN
  FOR i IN 1..{1082+k} LOOP
    UPDATE acct SET ver={base}+i WHERE ver=CASE WHEN i=1 THEN {k} ELSE {base-1}+i END
        AND code='account-code-with-long-name-{k:040d}';
    IF NOT FOUND THEN RAISE EXCEPTION 'missing hot key {k}'; END IF;
  END LOOP;
END$$;$w$);
"""
    text=text.replace(w.PREP,extra+w.PREP,1)
    block=Path('stream.sql').read_text().replace('HOT_KEYS',','.join(map(str,keys)))
    block=block.replace('keynum IN 1..11','keynum IN 1..17')
    return w.once(text,cases.timing.BLOCK,block).encode()
def edge(tenant,scatter,missing=False,decoy=False):
    """The unique requested row can be in the first or a much later prefix.
    If missing=True, a separate diagnostic asks for a non-existing ver too.
    """
    assert not decoy or tenant>1
    text=spread.generate(20000,scatter,False,n=1119).decode()
    code='account-code-with-long-name-%040d'%7
    changes=f"UPDATE acct SET tenant={tenant} WHERE ver=7 AND code='{code}';\n" if tenant!=1 else ''
    if decoy:
        changes+="UPDATE acct SET tenant=1,ver=7 WHERE ver=12;\n"
    text=w.once(text,'SET application_name',changes+'SET application_name')
    tests=f"""DO $answer$
DECLARE r record; n int;
BEGIN
    EXECUTE 'EXECUTE bt_probe(''{code}'',7)' INTO STRICT r;
    IF r.ver IS DISTINCT FROM 7 OR r.code IS DISTINCT FROM '{code}'
        OR r.tenant IS DISTINCT FROM {tenant} OR r.pad IS DISTINCT FROM 'x' THEN
        RAISE EXCEPTION 'missed actual tuple beyond probe limit';
    END IF;
    EXECUTE 'EXECUTE bt_probe(''{code}'',-1)' INTO r;
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN RAISE EXCEPTION 'unexpected match on absent value'; END IF;
    EXECUTE 'EXECUTE bt_probe(NULL,7)' INTO r;
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN RAISE EXCEPTION 'unexpected NULL match'; END IF;
END
$answer$;
"""
    if missing:
        tests=f"""\\echo STEP absent
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE bt_probe('{code}',-1);
"""+tests
    text=w.once(text,cases.timing.BLOCK+Path('lifecycle.sql').read_text(),tests)
    if tenant!=1:
        marker="SELECT dblink_disconnect('writer');"
        text=w.once(text,marker,marker+f"\nUPDATE acct SET tenant=1 WHERE code='{code}';")
    return text.encode()

def write(folder):
    folder=Path(folder)
    old.write({k+'-pinned-live.sql':spread.generate(*v) for k,v in matrix.items()},folder/'klimit')
    Path('klimit.json').write_bytes((json.dumps(matrix,indent=1)+'\n').encode())
    old.write({'set'+str(n)+'-pinned-live.sql':many(n) for n in (1,2,3,4,5,8)},folder/'kmany')
    t={name+'-pinned-live.sql':edge(*v) for name,v in {
        'early':(1,4096,True),'late':(5000,4096,True),'decoy':(5000,4096,True,True),
        'flat':(1,1,True),'next':(2,2,True,True)}.items()}
    test={p.name:p.read_bytes() for p in (folder/'kassertions').glob('*.sql')}
    assert len(test)==19
    old.write(t|test,folder/'klimitchecks')
    old.write(t|test,folder/'klimitassert')
    old.write({p.name:p.read_bytes() for p in (folder/'ksparse').glob('*.sql')},folder/'kcapreplay')
    selected={k+'-pinned-live.sql':spread.generate(*matrix[k]) for k in ('single28','high28','several4','top28')}
    selected.update({c+'-pinned-live.sql':outcomes.make(outcomes.histories[c]) for c in ('rare2','hidden2','wide20','split20')})
    wire=Path('wire.sql').read_text()
    old.write({k:w.once(body.decode(),cases.timing.BLOCK+Path('lifecycle.sql').read_text(),wire).encode()
               for k,body in selected.items()},folder/'kwirelimit')
    old.write({p.name:p.read_bytes() for p in (folder/'kwirelimit').glob('*.sql')},folder/'kprotocolcheck')
if __name__=='__main__':write(sys.argv[1])
