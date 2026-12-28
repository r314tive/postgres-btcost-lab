"""Two real PostgreSQL backends. SQL statement order is the barrier, no sleeping."""
from pathlib import Path
import sys
import different
from different import fixtures, once, LOOKUP
from fixtures import design
import compact
import regress
import reinsert

EARLY="t002844-pinned-before.sql"
LATE="t002844-pinned-after.sql"
EXPLAIN="EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) "
PREP="PREPARE bt_probe(text, int) AS SELECT * FROM acct WHERE code = $1 AND ver = $2;\n"
CONN=r"""CREATE EXTENSION dblink;
SELECT dblink_connect('writer', format('host=%s port=%s dbname=%s user=%s',
  current_setting('data_directory'),current_setting('port'),current_database(),current_user));
SELECT 1 / ((pid <> pg_backend_pid())::int) AS separate FROM
  dblink('writer','SELECT pg_backend_pid()') AS d(pid int) \gset
"""
END="DEALLOCATE bt_probe;\nROLLBACK;\n"

def probe(key,ver,tag):
    return ("\\echo STEP "+tag+"\n"+EXPLAIN+
            "EXECUTE  bt_probe('account-code-with-long-name-%040d', %d);\n"%(key,ver))

def inspect(tag):
    return ("\\echo STEP "+tag+"\n"+"""SELECT json_build_object(
 'xmin',pg_snapshot_xmin(pg_current_snapshot())::text,
 'xmax',pg_snapshot_xmax(pg_current_snapshot())::text,
 'pages',pg_relation_size('acct')/8192,
 'prior_pages',(SELECT relpages FROM pg_class WHERE oid='acct'::regclass),
 'oid','acct_u'::regclass::oid,
 'writer',EXISTS (SELECT FROM pg_locks WHERE relation='acct'::regclass
    AND pid<>pg_backend_pid() AND mode='RowExclusiveLock' AND granted),
 'dead',pg_stat_get_dead_tuples('acct'::regclass),
 'updates',pg_stat_get_tuples_updated('acct'::regclass));
""")

def writer(key,count,finish):
    # All new versions are uncommitted in one transaction at the 'open' barrier.
    return """SELECT dblink_exec('writer','BEGIN');
SELECT dblink_exec('writer',$w$DO $$
BEGIN
  FOR i IN 1..%d LOOP
    UPDATE acct SET ver=5000+i WHERE ver=CASE WHEN i=1 THEN %d ELSE 4999+i END;
    IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;
  END LOOP;
END$$;$w$);
"""%(count,key)+("SELECT dblink_exec('writer','COMMIT');\nSELECT dblink_exec('writer','DO $$BEGIN PERFORM pg_stat_force_next_flush(); END$$;');\n" if finish else "")

def concurrent(phase="reuse",key=7,count=1199,finish=False,repeat=0,refresh=False,unrelated=False):
    """The earlier batch covers 9. Writer changes 7 or 9. Target is normally 7."""
    sql=fixtures.dev()[EARLY].decode()
    sql=once(sql,"previous_ver int := 7;","previous_ver int := 9;")
    sql=once(sql,(LOOKUP%7).decode(),(LOOKUP%9).decode())
    sql=once(sql,"CREATE TABLE acct",CONN+"CREATE TABLE acct")
    sql=sql.replace("', 3199)","', %d)"%(5000+count if finish and key==7 else 7))
    head,tail=sql.split(PREP,1)
    main,controls=tail.split(END,1)
    start=writer(key,count,finish)
    if unrelated:
        start="SELECT dblink_exec('writer','DO $$BEGIN PERFORM pg_current_xact_id(); END$$;');\n"
    if refresh:
        start+="ANALYZE acct;\n"
    before="BEGIN;\nSELECT current_setting('enable_seqscan')"
    if phase=="before":
        head=once(head,before,start+before)
    head=once(head,"\\echo OBS prior\n",inspect("priorstate")+"\\echo OBS prior\n")
    if phase=="between":
        head+=start
    head+=PREP
    if phase in ("reuse","discard","noop"):
        head+=probe(9,3199,"warm")
        if phase!="noop":
            head+=start
        if phase=="discard":
            head+="DISCARD PLANS;\n"
    head+=inspect("readstate")
    split=main.index(EXPLAIN,1)
    extra="".join(probe(7,5000+count if finish and key==7 else 7,"again%d"%i) for i in range(repeat))
    main=main[:split]+extra+main[split:]
    complete="" if finish or unrelated or phase=="noop" else "SELECT dblink_exec('writer','ROLLBACK');\n"
    return (head+main+END+complete+"SELECT dblink_disconnect('writer');\n"+controls).encode()

def original():
    return {f:s for f,s in fixtures.dev().items() if f in (EARLY,LATE)}

def pilot():
    return dict(original(),**{"live-pinned-"+k+".sql":concurrent(k) for k in ("before","between","reuse","discard")})

def race():
    out=pilot()
    for phase in ("before","between","reuse","discard"):
        out["committed-pinned-"+phase+".sql"]=concurrent(phase,finish=True)
    for k in ("reuse","discard"):
        out["repeat-pinned-"+k+".sql"]=concurrent(k,repeat=3)
    out.update({"quiet-pinned-noop.sql":concurrent("noop"),
                "otherkey-pinned-reuse.sql":concurrent("reuse",key=3199),
                "unrelated-pinned-between.sql":concurrent("between",unrelated=True),
                "refreshed-pinned-before.sql":concurrent("before",refresh=True)})
    return out

def cut():
    return dict(original(),**different.cells(),**reinsert.cells())

def stress():
    cases={}
    for arm in ("between","reuse","discard"):
        # A writer may have a different statistics setting. Force a flush on commit.
        open_writer="SELECT dblink_exec('writer','BEGIN');"
        off="SELECT dblink_exec('writer','SET track_counts = off');\n"+open_writer
        s=concurrent(arm,count=947,finish=True).decode()
        cases["off-pinned-"+arm+".sql"]=once(s,open_writer,off).encode()
    for arm in ("reuse","discard"):
        s=concurrent(arm,key=3199,count=953).decode()
        start=EXPLAIN+"EXECUTE bt_probe("
        head,rest=s.split(start,1)
        cases["same-pinned-"+arm+".sql"]=(head+probe(9,3199,"again0")+start+rest).encode()
    for name,n in (("low",0),("medium",96),("high",4224)):
        # Allocate OIDs via normal SQL. Do not mask, alias or change the prior query.
        ddl="" if not n else ("CREATE TYPE ballast AS ENUM ("+
                ",".join("'%d'"%j for j in range(n))+");\n")
        for label in (EARLY,LATE):
            body=fixtures.dev()[label].decode()
            body=once(body,"\\echo OBS prior\n",inspect("priorstate")+"\\echo OBS prior\n")
            cases[name+label[label.index("-"):]]=(ddl+body).encode()
    return cases

def repair():
    cases={**cut(),**race(),**stress()}
    # Measure size with the new chain in progress. Commit after the prior.
    # No new relation growth between the two reader snapshots.
    for n in (759,1133):
        body=concurrent("before",count=n,refresh=True).decode()
        start="SELECT dblink_exec('writer','BEGIN');"
        body=once(body,start,"SELECT dblink_exec('writer','SET track_counts = off');\n"+start)
        body=once(body,"SELECT dblink_exec('writer','ROLLBACK');\n","")
        body=once(body,PREP+"\\echo STEP readstate",
            "SELECT dblink_exec('writer','COMMIT');\n"+PREP+"\\echo STEP readstate")
        body=body.replace("', 7)","', %d)"%(5000+n))
        cases["stale%d-pinned-before.sql"%n]=body.encode()
    return cases

def twins(spec=(("silent",1061),("normal",1061),("short",513))):
    cases={}
    for mode,n in spec:
        for key in (6,7):
            body=concurrent("before",key=key,count=n,refresh=True).decode()
            start="SELECT dblink_exec('writer','BEGIN');"
            setup=("SELECT dblink_exec('writer','SET track_counts = off');\n" if mode!="normal"
                else "SELECT dblink_exec('writer','DO $$BEGIN PERFORM pg_stat_force_next_flush(); END$$;');\n")
            body=once(body,start,setup+start)
            body=once(body,"SET ver=5000+i WHERE",
                "SET ver=CASE WHEN i=%d THEN %d ELSE 5000+i END WHERE"%(n,key))
            body=once(body,"SELECT dblink_exec('writer','ROLLBACK');\n","")
            start_read="BEGIN;\nSELECT current_setting('enable_seqscan')"
            body=once(body,start_read,"SELECT dblink_exec('writer','COMMIT');\n"+start_read)
            # At read time the input digest of both reader suffixes is identical.
            cases[mode+"-pinned-key%d.sql"%key]=body.encode()
    return cases

def fit():
    extra=twins([("extra%d"%n,n) for n in (141,327,652,1284)])
    return {**repair(),**twins(),**extra}

def classic():
    return {f"{i}{name}":sql for i,group in enumerate((fixtures.controls(),compact.fresh(),regress.stretch(),compact.repair()))
            for name,sql in group.items()}

if __name__=="__main__":
    for k in sys.argv[2:]:
        design.save(globals()[k](),Path(sys.argv[1])/k)
