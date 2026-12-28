"""A cheaper but ambiguous proxy. Read counters that this revision already maintains."""
from pathlib import Path
import sys
import fixtures
from fixtures import design,dev
from generate import COST, render, once
from guard import guard

SNAP = b"""SELECT 'BENCH ' || json_build_object(
 'scans',pg_stat_get_xact_idx_numscans('acct_u'::regclass),
 'returned',pg_stat_get_xact_idx_tuples_returned('acct_u'::regclass),
 'fetched',pg_stat_get_xact_idx_tuples_fetched('acct_u'::regclass),
 'blocks',pg_stat_get_xact_idx_blocks_fetched('acct_u'::regclass),
 'hits',pg_stat_get_xact_idx_blocks_hit('acct_u'::regclass));
"""


def record(sql):
    marker=b"PREPARE bt_probe("
    return sql.replace(marker,SNAP+marker,1)


def probes():
    return {k:record(v) for k,v in dev().items()}


def collision():
    files=probes()
    for n in (1349,1537,1823,2027):
        for order in ["before","after"]:
            arm="pinned-"+order
            body=files["t002844-"+arm+".sql"]
            if body.count(b"1..1199 LOOP")!=1 or body.count(b", 3199)")!=3:
                raise ValueError("unexpected hot chain")
            body=body.replace(b"1..1199 LOOP",f"1..{n} LOOP".encode())
            body=body.replace(b", 3199)",f", {2000+n})".encode())
            files[f"u{n}-{arm}.sql"]=body
    return files


HELPER=r'''
/* Zero extra B-tree writes. The discovery query observed a metadata
 * access plus the ordinary descent and one more buffer access. Nothing
 * in this counter identifies the last access as a successful hint. */
static bool
lab_extra_buffer(IndexOptInfo *ix, double updates)
{
    PgStat_EntryRef *entry;
    PgStat_IndexCounts *p;

    if (ix->tree_height < 0)
        return false;
    entry = pgstat_fetch_pending_entry(PGSTAT_KIND_INDEX, MyDatabaseId, ix->indexoid);
    if (!entry)
        return false;
    p = &((PgStat_RelationStatus *) entry->pending)->idx;
    return p->numscans == 1 && p->tuples_fetched == 1 &&
        p->tuples_returned == updates + 1 &&
        p->blocks_fetched == ix->tree_height + 3;
}
'''


def proxy(source):
    cost=guard(source)[COST]
    cost=once(cost,"\nextern bool lab_recent_mark(Oid indexid, double updates);\n","")
    cost=once(cost,"/* The discovery workload",HELPER+"\n/* The discovery workload")
    cost=once(cost,"/* Abstain unless the batch covers the table-wide non-HOT update count. */",
              "/* Compare an ambiguous buffer signal against the observed marks. */")
    cost=once(cost,"if (lab_recent_mark(index->indexoid,","if (lab_extra_buffer(index,")
    return {COST:cost}


if __name__=="__main__":
    from generate import BT,READ,HEAP
    target=Path(sys.argv[1])
    source={k:(target/k).read_text(encoding="utf-8") for k in (COST,BT,READ,HEAP)}
    with (Path(sys.argv[2])/"proxy.patch").open("xb") as f:
        f.write(render(source,proxy))
