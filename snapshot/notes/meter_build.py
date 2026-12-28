"""Build a lab-only SQL-callable meter from the same heapam scan as the server.
Run in the disposable guest, as the user owning the two install prefixes.
"""
from pathlib import Path
import subprocess as sp,hashlib
ROOT=Path.home()
SRC='dc177f704e9b172f55573ed97be4f7a016a93dbd8e8cc3c1b91d85a1f2e6364e'
before=r'''
#include "access/genam.h"
#include "access/table.h"
#include "catalog/pg_am_d.h"
#include "catalog/pg_opfamily_d.h"
#include "executor/instrument.h"
#include "executor/instrument_node.h"
#include "executor/tuptable.h"
#include "miscadmin.h"
#include "utils/fmgroids.h"
#include "utils/snapmgr.h"
PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(bt_meter);

/* The first member is passed to the stock AM. No backend-global state. */
typedef struct Meter {
    IndexScanInstrumentation inst;
    int64 start;
    int64 limit;
    bool stopped;
} Meter;
static inline int64 used_buffers(void)
{
    return pgBufferUsage.shared_blks_hit + pgBufferUsage.shared_blks_read
         + pgBufferUsage.local_blks_hit + pgBufferUsage.local_blks_read;
}
'''
hook=r'''
        Meter *m = (Meter *) scan->instrument;

        CHECK_FOR_INTERRUPTS();
        if (used_buffers() - m->start >= m->limit)
        {
            m->stopped = true;
            return false;
        }
'''
after=r'''
/*
 * Only for the disposable lab table, under a single MVCC snapshot.
 * Return exact multiplicity of id=$4 among visible entries a=$3,
 * or -1 to discard the entire partial result and use a second path.
 */
Datum
bt_meter(PG_FUNCTION_ARGS)
{
    Relation heap, idx;
    ScanKeyData key;
    TupleTableSlot *slot;
    IndexScanDesc scan;
    Snapshot snap = GetActiveSnapshot();
    Meter state = {0};
    int64 count = 0;
    int64 target = PG_GETARG_INT64(3);
    int limit = PG_GETARG_INT32(4);

    if (!superuser() || !IsMVCCSnapshot(snap) || limit < 1)
        elog(ERROR, "lab only, MVCC and positive budget required");
    heap = table_open(PG_GETARG_OID(0), AccessShareLock);
    idx = index_open(PG_GETARG_OID(1), AccessShareLock);
    if (strcmp(RelationGetRelationName(heap), "t") ||
        strcmp(RelationGetRelationName(idx), "t_a") ||
        heap->rd_rel->relam != HEAP_TABLE_AM_OID ||
        heap->rd_rel->relkind != RELKIND_RELATION ||
        heap->rd_rel->relrowsecurity ||
        RelationGetDescr(heap)->natts != 4 ||
        TupleDescAttr(RelationGetDescr(heap),0)->atttypid != INT8OID ||
        TupleDescAttr(RelationGetDescr(heap),2)->atttypid != TEXTOID ||
        idx->rd_rel->relam != BTREE_AM_OID ||
        idx->rd_index->indrelid != RelationGetRelid(heap) ||
        !idx->rd_index->indisvalid || idx->rd_index->indcheckxmin ||
        idx->rd_index->indnatts != 1 || idx->rd_index->indkey.values[0] != 3 ||
        idx->rd_opfamily[0] != TEXT_BTREE_FAM_OID ||
        idx->rd_indcollation[0] != PG_GET_COLLATION() ||
        RelationGetIndexPredicate(idx) != NIL)
        elog(ERROR, "wrong fixture");

    ScanKeyEntryInitialize(&key, 0, 1, BTEqualStrategyNumber,
                           InvalidOid, PG_GET_COLLATION(), F_TEXTEQ,
                           PG_GETARG_DATUM(2));
    slot = table_slot_create(heap, NULL);
    state.limit = limit;
    state.start = used_buffers();
    scan = index_beginscan(heap, idx, false, snap, &state.inst, 1, 0, SO_HINT_REL_READ_ONLY);
    index_rescan(scan, &key, 1, NULL, 0);
    if (!scan->usebatchring || scan->xs_want_itup)
        elog(ERROR, "expected plain batch scan");
    while (heapam_index_plain_batch_getnext_slot(scan, ForwardScanDirection, slot))
    {
        bool isnull;
        Datum id = slot_getattr(slot, 1, &isnull);
        if (scan->xs_recheck)
            elog(ERROR, "expected exact btree");
        if (!isnull && DatumGetInt64(id) == target)
            count++;
        ExecClearTuple(slot);
    }
    ExecDropSingleTupleTableSlot(slot);
    index_endscan(scan);
    index_close(idx, AccessShareLock);
    table_close(heap, AccessShareLock);
    PG_RETURN_INT64(state.stopped ? -1 : count);
}
'''
def build(block):
    h=ROOT/f'b{block}'
    src=(h/'src/src/backend/access/heap/heapam_indexscan.c').read_bytes()
    assert hashlib.sha256(src).hexdigest()==SRC
    s=src.decode()
    header=s.split('/*\n * TID-based lookup')[0]
    funcs=s[s.index('/* xs_getnext_slot callback: amgetbatch, plain index scan'): ]
    loc='\t\tbool\t\tall_visible;\n\n\t\t/*\n\t\t * Get the next TID'
    assert funcs.count(loc)==1 and 'heapam_fetch_tid(' not in header
    original=loc.split('\n\n')[0]
    funcs=funcs.replace(loc,original+hook+loc[len(original):])
    output=h/'inst/lib/postgresql/bt_meter.so'
    sp.run(['cc','-shared','-fPIC','-O1','-Werror=implicit-function-declaration','-I'+str(h/'inst/include/postgresql/server'),'-o',output,'-xc','-'],
           input=header+before+funcs+after,text=True,check=True)
    print(block,hashlib.sha256(output.read_bytes()).hexdigest())
if __name__=='__main__':
    for b in (8,32):build(b)
