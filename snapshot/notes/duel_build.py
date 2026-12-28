"""Two alternating exact scans. Test-only function, pinned heap AM layout."""
from pathlib import Path
import meter_build as m
body=r'''
PG_FUNCTION_INFO_V1(bt_duel);

/* Exact multiplicity with no partial output. Never expose outside the fixture. */
Datum
bt_duel(PG_FUNCTION_ARGS)
{
    Snapshot snap = GetActiveSnapshot();
    Relation heap, idx[2];
    ScanKeyData keys[2];
    TupleTableSlot *slots[2];
    IndexScanDesc scans[2];
    Meter states[2] = {0};
    int64 count[2] = {0}, spent[2] = {0};
    Datum param = PG_GETARG_DATUM(3);
    int64 target = PG_GETARG_INT64(4);
    int step = PG_GETARG_INT32(5);
    int side = step == -1;
    int64 answer;

    if (!superuser() || !IsMVCCSnapshot(snap) || step < -1)
        elog(ERROR, "lab only");
    heap = table_open(PG_GETARG_OID(0), AccessShareLock);
    idx[0] = index_open(PG_GETARG_OID(1), AccessShareLock);
    idx[1] = index_open(PG_GETARG_OID(2), AccessShareLock);
    if (strcmp(RelationGetRelationName(heap), "t") ||
        heap->rd_rel->relam != HEAP_TABLE_AM_OID ||
        heap->rd_rel->relkind != RELKIND_RELATION ||
        heap->rd_rel->relrowsecurity ||
        RelationGetDescr(heap)->natts != 4 ||
        TupleDescAttr(RelationGetDescr(heap),0)->atttypid != INT8OID ||
        TupleDescAttr(RelationGetDescr(heap),1)->atttypid != INT4OID ||
        TupleDescAttr(RelationGetDescr(heap),2)->atttypid != TEXTOID)
        elog(ERROR, "wrong fixture");
    for (int j=0; j<2; j++)
    {
        Relation x = idx[j];
        if (strcmp(RelationGetRelationName(x), j ? "t_by_id" : "t_a") ||
            x->rd_rel->relam != BTREE_AM_OID ||
            x->rd_index->indrelid != RelationGetRelid(heap) ||
            !x->rd_index->indisvalid || x->rd_index->indcheckxmin ||
            x->rd_index->indnatts != j+1 || x->rd_index->indnkeyatts != j+1 ||
            x->rd_index->indkey.values[j] != (j ? 1 : 3) ||
            (j && x->rd_index->indkey.values[0] != 2) ||
            x->rd_opfamily[j] != (j ? INTEGER_BTREE_FAM_OID : TEXT_BTREE_FAM_OID) ||
            (!j && x->rd_indcollation[0] != PG_GET_COLLATION()) ||
            RelationGetIndexPredicate(x) != NIL)
            elog(ERROR, "wrong index");
        ScanKeyEntryInitialize(&keys[j], 0, j+1, BTEqualStrategyNumber,
                               InvalidOid, j ? InvalidOid : PG_GET_COLLATION(),
                               j ? F_INT8EQ : F_TEXTEQ,
                               j ? Int64GetDatum(target) : param);
        slots[j] = table_slot_create(heap, NULL);
        scans[j] = index_beginscan(heap, x, false, snap, &states[j].inst, 1, 0,
                                   SO_HINT_REL_READ_ONLY);
        index_rescan(scans[j], &keys[j], 1, NULL, 0);
        if (!scans[j]->usebatchring || scans[j]->xs_want_itup)
            elog(ERROR, "expected plain batch scan");
    }
    for (;;)
    {
        int j = side;
        Meter *s = &states[j];
        s->start = used_buffers();
        s->stopped = false;
        s->limit = step <= 0 ? PG_INT64_MAX : spent[1-j] + step - spent[j];
        if (s->limit <= 0)
            elog(ERROR, "budget ordering");
        while (heapam_index_plain_batch_getnext_slot(scans[j], ForwardScanDirection, slots[j]))
        {
            bool isnull;
            Datum arg = slot_getattr(slots[j], j ? 3 : 1, &isnull);
            if (scans[j]->xs_recheck)
                elog(ERROR, "expected exact btree");
            if (!isnull && (j ? DatumGetBool(DirectFunctionCall2Coll(texteq, PG_GET_COLLATION(), arg, param))
                              : DatumGetInt64(arg) == target))
                count[j]++;
            ExecClearTuple(slots[j]);
        }
        spent[j] += used_buffers() - s->start;
        if (!s->stopped)
        {
            answer = count[j];
            break;
        }
        side = 1-j;
    }
    for (int j=1; j>=0; j--)
    {
        ExecDropSingleTupleTableSlot(slots[j]);
        index_endscan(scans[j]);
        index_close(idx[j], AccessShareLock);
    }
    table_close(heap, AccessShareLock);
    PG_RETURN_INT64(answer);
}
'''
def build(block):
    src=Path(m.__file__).read_text()
    assert src.count('bt_meter.so')==1
    tmp={'__name__':'lab'}
    exec(src.replace('bt_meter.so','bt_duel.so'),tmp)
    tmp['before']=tmp['before'].replace('PG_FUNCTION_INFO_V1(bt_meter);','#include "utils/builtins.h"')
    tmp['after']=body
    tmp['build'](block)
if __name__=='__main__':
    for b in (8,32):build(b)
