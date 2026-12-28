"""Independent repeated-parameter and state-change challenges."""
import sys,json
from pathlib import Path
import cases, old
w=cases.w
follow={
  'newshort': (296,1,'fresh',1,7),
  'newmid': (743,3,'fresh',1,7),
  'newrare': (1007,0,'fresh',1,7),
  'newfew': (1149,11,'stale',1,7),
  'newwarm': (998,76,'fresh',1,7),
  'newpopular': (979,431,'fresh',1,7),
  'newstale': (979,431,'stale',1,7),
  'newdense': (1085,311,'stale',1,7),
  'newover': (1442,0,'fresh',1,7),
  'other': (1007,0,'fresh',1,6),
  'multifresh': (1085,0,'fresh',32,7),
  'multistale': (1085,0,'drift',32,7),
  'manyhidden': (1085,0,'drift',96,7),
  'newunstable': (1026,170,'drift',32,7),
}
def make(row):
    n,c,state,prefixes,k=row
    sql=cases.make(n,c,'fresh' if state=='drift' else state,1 if state=='drift' else prefixes,k,True).decode()
    if state=='drift':
        sql=w.once(sql,'SET application_name',f"UPDATE acct SET tenant=1+mod(ver,{prefixes}) WHERE ver BETWEEN 12 AND 2000;\nSET application_name")
    return sql.encode()

def changes():
    out={}
    for name in ('steady','grow','skip','rollback','high','self','othercommit'):
        body=cases.make(1067,470 if name=='high' else 0,'stale').decode()
        body=body.replace(cases.timing.BLOCK,'')
        flip=''
        if name=='grow':
            flip="SELECT dblink_exec('shift','UPDATE acct SET ver=7 WHERE ver>=12 AND ver<=2000 AND mod(ver,4)=0');\n"
        if name=='skip':
            flip="SELECT dblink_exec('shift','UPDATE acct SET tenant=1+mod(ver,48) WHERE ver>=12 AND ver<=2000');\n"
        if name=='self':
            flip="UPDATE acct SET ver=7 WHERE ver>=12 AND ver<=2000 AND mod(ver,4)=0;\n"
        if name=='othercommit':
            flip="SELECT dblink_exec('shift','DO $$BEGIN PERFORM pg_current_xact_id(); END$$;');\n"
        if name=='rollback':
            flip="SELECT dblink_exec('writer','ROLLBACK');\n"
            body=w.once(body,flip,'')
        if "'shift'" in flip:
            extra="SELECT dblink_connect('shift', format('host=%s port=%s dbname=%s user=%s',current_setting('data_directory'),current_setting('port'),current_database(),current_user));\n"
            flip=extra+flip+"SELECT dblink_disconnect('shift');\n"
        probe=''.join(w.probe(7,7,'again%02d'%j) for j in range(34 if name=='high' else 10))
        marker='\\echo CASE hot\n\\g\n'
        body=w.once(body,marker,marker+flip+probe)
        # Query results when no matching tuple exists, and a normal cold lookup.
        checks="""DO $check$
DECLARE r record; n int;
BEGIN
    EXECUTE 'EXECUTE bt_probe(NULL,7)' INTO r;
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN RAISE EXCEPTION 'NULL parameter'; END IF;
    EXECUTE 'EXECUTE bt_probe(''missing'',7)' INTO r;
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN RAISE EXCEPTION 'missing'; END IF;
    EXECUTE 'EXECUTE bt_probe(''account-code-with-long-name-%040d'',8)' INTO r;
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN RAISE EXCEPTION 'wrong version'; END IF;
    EXECUTE 'EXECUTE bt_probe(''account-code-with-long-name-%040d'',7)' INTO STRICT r;
    IF r.ver<>7 OR r.code<> 'account-code-with-long-name-%040d' OR r.tenant<>1 OR r.pad<>'x' THEN
        RAISE EXCEPTION 'wrong answer after transition';
    END IF;
END
$check$;
"""%(7,7,7)
        body=body.replace(w.END,checks+w.END,1)
        out[name+'-pinned-live.sql']=body.encode()
    return out

if __name__=='__main__':
    folder=Path(sys.argv[1])
    old.write({k+'-pinned-live.sql':make(v) for k,v in follow.items()},folder/'kfollow')
    old.write(changes(),folder/'kchange')
    Path('kfollow.json').write_bytes((json.dumps(follow,indent=1)+'\n').encode())
