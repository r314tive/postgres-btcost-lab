"""Follow-up to pulse. Keep existing batch size, with a conservative abstention rule."""
from generate import BT, COST, after, before, once, pulse

HELPER = r'''
#include "utils/snapmgr.h"
#include "utils/snapshot.h"

static TransactionId lab_xmax;
static int lab_batch_dead;

bool
lab_recent_mark(Oid indexid, double updates)
{
    Snapshot snap;

    if (lab_marked != indexid || lab_batch_dead != updates || !ActiveSnapshotSet())
        return false;
    snap = GetActiveSnapshot();
    return snap->snapshot_type == SNAPSHOT_MVCC && !snap->takenDuringRecovery &&
        TransactionIdEquals(snap->xmax, lab_xmax);
}
'''

PUBLISH = r'''        /* Observed only in the cold branch after finishing the hint update.
         * numDead counts submitted TIDs. One successful hint is not a
         * certificate that all candidates fit complete posting lists.
         */
        if (RelationGetRelid(rel) >= FirstNormalObjectId &&
            rel->rd_index->indisunique && rel->rd_index->indnatts == 1 &&
            scan->heapRelation != NULL && !scan->xs_want_itup &&
            scan->parallel_scan == NULL && scan->numberOfKeys == 1 &&
            scan->keyData[0].sk_strategy == BTEqualStrategyNumber &&
            !(scan->keyData[0].sk_flags & (SK_SEARCHARRAY | SK_ISNULL | SK_ROW_HEADER)) &&
            scan->xs_snapshot->snapshot_type == SNAPSHOT_MVCC &&
            batch->lastItem - batch->firstItem == batch->numDead)
        {
            lab_marked = RelationGetRelid(rel);
            lab_xmax = scan->xs_snapshot->xmax;
            lab_batch_dead = batch->numDead;
        }
'''

PARAM = r'''
/* The discovery workload showed a second-key penalty after replanning.
 * Accept only a simple ordinary point path with one external parameter.
 * No comparison of key data, relation opening or extra stats lookup.
 */
static bool
lab_parameter_point(IndexPath *path)
{
    IndexOptInfo *ix = path->indexinfo;
    IndexClause *ic;
    RestrictInfo *ri;
    OpExpr *op;
    Node *rhs;

    if (ix->ncolumns != 1 || ix->nkeycolumns != 1 || ix->indexkeys[0] <= 0 ||
        ix->indexprs != NIL || path->path.pathtype != T_IndexScan ||
        path->path.param_info != NULL || list_length(path->indexclauses) != 1)
        return false;
    ic = linitial_node(IndexClause, path->indexclauses);
    if (ic->lossy || ic->indexcol != 0 || list_length(ic->indexquals) != 1)
        return false;
    ri = linitial_node(RestrictInfo, ic->indexquals);
    if (!IsA(ri->clause, OpExpr))
        return false;
    op = (OpExpr *) ri->clause;
    if (list_length(op->args) != 2 || !IsA(linitial(op->args), Var))
        return false;
    rhs = lsecond(op->args);
    return IsA(rhs, Param) && ((Param *) rhs)->paramkind == PARAM_EXTERN &&
        op_strict(op->opno);
}
'''


def guard(source):
    changed = pulse(source)
    bt = changed[BT]
    start = bt.index("bool\nlab_recent_mark(Oid indexid)")
    stop = bt.index("\n}",start)+2
    bt = bt[:start]+HELPER+bt[stop:]
    start = bt.index("        if (RelationGetRelid(rel) >= FirstNormalObjectId && rel->rd_index->indisunique)")
    stop = bt.index(";\n",start)+2
    bt = bt[:start]+PUBLISH+bt[stop:]
    cost = changed[COST]
    cost = before(cost,"/*\n * Stress candidate: consider one additional TID",PARAM+"\n")
    cost = once(cost,"btcost_version_pressure(PlannerInfo *root, IndexOptInfo *index,",
                      "btcost_version_pressure(PlannerInfo *root, IndexPath *path,")
    idx = cost.index("{\n",cost.index("btcost_version_pressure(PlannerInfo *root, IndexPath *path,"))+2
    cost = cost[:idx]+"\tIndexOptInfo *index = path->indexinfo;\n"+cost[idx:]
    cost = once(cost,"pressure = btcost_version_pressure(root, index,","pressure = btcost_version_pressure(root, path,")
    cost = once(cost,"/* Upper test of one-bit feedback. Only discounts heap work. */",
                "/* Abstain unless the batch covers the table-wide non-HOT update count. */")
    cost = once(cost,"if (index->nkeycolumns == 1 && lab_recent_mark(index->indexoid))",
                "if (lab_recent_mark(index->indexoid,\n"
                "                                        local.tuples_updated - local.tuples_hot_updated) &&\n"
                "                        lab_parameter_point(path))")
    old = "extern bool lab_recent_mark(Oid indexid);"
    new = "extern bool lab_recent_mark(Oid indexid, double updates);"
    return {BT:once(bt,old,new),COST:once(cost,old,new)}
