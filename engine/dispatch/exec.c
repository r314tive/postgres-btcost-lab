/* Experimental serial point scans. This lives in nodeIndexscan.c. */
#include "access/tableam_indexscan.h"
#include "commands/explain.h"
#include "commands/explain_format.h"
#include "nodes/extensible.h"

typedef struct LabDispatch
{
	CustomScanState css;
	IndexScanState *u;
	IndexScanState *v;
	IndexScanState *chosen;
	int			flags;
	int			tids;
	bool veto;
    int64 span;
	int64		probe_b;
	int64		setup_b;
	bool        empty;
} LabDispatch;

static int64
lab_buffers(void)
{
	return pgBufferUsage.shared_blks_hit + pgBufferUsage.shared_blks_read +
		pgBufferUsage.local_blks_hit + pgBufferUsage.local_blks_read;
}

static IndexScanState *
lab_open(LabDispatch *s, bool use_v)
{
	IndexScanState **slot = use_v ? &s->v : &s->u;
	CustomScan *plan = (CustomScan *) s->css.ss.ps.plan;
	EState	   *estate = s->css.ss.ps.state;
	MemoryContext old;

	if (*slot != NULL)
		return *slot;
	old = MemoryContextSwitchTo(estate->es_query_cxt);
	*slot = (IndexScanState *) ExecInitNode(list_nth(plan->custom_plans, use_v ? 1 : 0),
											estate, s->flags);
	s->css.custom_ps = lappend(s->css.custom_ps, *slot);
	MemoryContextSwitchTo(old);
	return *slot;
}

static void
lab_begin(CustomScanState *css, EState *estate, int eflags)
{
	LabDispatch *s = (LabDispatch *) css;

	s->flags = eflags;
	s->tids = -1;
	s->span = -1;
	if (eflags & EXEC_FLAG_EXPLAIN_ONLY)
	{
		lab_open(s, false);
		lab_open(s, true);
	}
	else
		lab_open(s, LAB_MODE == 1);
}

/* No heap tuple is fetched here. The normal heap AM advances from just
 * before firstItem and consumes the preloaded batch exactly once. */
static void
lab_select(LabDispatch *s)
{
	EState	   *estate = s->css.ss.ps.state;
	IndexScanState *u = s->u;
	IndexScanDesc scan;
	IndexScanBatch b;
	BatchRingItemPos *pos;
	bool		trace = s->css.ss.ps.instrument != NULL;
	int64		start = trace ? lab_buffers() : 0;
	bool		use_v = false;

	if (LAB_MODE <= 1)
	{
		s->chosen = lab_open(s, LAB_MODE == 1);
		return;
	}
	s->chosen = u;
	if (!ScanDirectionIsForward(estate->es_direction) || estate->es_epq_active ||
		estate->es_snapshot->snapshot_type != SNAPSHOT_MVCC)
		return;
	if (u->iss_NumRuntimeKeys && !u->iss_RuntimeKeysReady)
		ExecReScan((PlanState *) u);
	scan = index_beginscan(u->ss.ss_currentRelation, u->iss_RelationDesc,
						   false, estate->es_snapshot, u->iss_Instrument,
						   u->iss_NumScanKeys, 0,
						   ScanRelIsReadOnly(&u->ss) ? SO_HINT_REL_READ_ONLY : SO_NONE);
	u->iss_ScanDesc = scan;
	index_rescan(scan, u->iss_ScanKeys, u->iss_NumScanKeys, NULL, 0);
	if (!scan->usebatchring)
		return;
	pos = &scan->batchringbuf.scanPos;
	b = tableam_index_fetch_next_batch(scan, ForwardScanDirection, NULL, pos);
	if (!b)
	{
		s->empty = true;
		s->tids = 0;
		s->probe_b = trace ? lab_buffers() - start : 0;
		return;
	}
	tableam_index_scanpos_nextbatch(scan, ForwardScanDirection, b);
	pos->item = b->firstItem - 1;
	s->tids = b->lastItem - b->firstItem + 1;
	if (LAB_MODE == 3 || trace)
	{
		BlockNumber lo = ItemPointerGetBlockNumber(&b->items[b->firstItem].tableTid);
		BlockNumber hi = ItemPointerGetBlockNumber(&b->items[b->lastItem].tableTid);

		s->span = hi >= lo ? (int64) hi - lo : (int64) lo - hi;
	}
	use_v = (LAB_MODE == 3 ? s->span : s->tids) > LAB_LIMIT;
	s->probe_b = trace ? lab_buffers() - start : 0;
	if (use_v && LAB_MODE == 5)
    {
        CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
        ParamListInfo params = estate->es_param_list_info;
        if (cp->custom_private && params && params->numParams >= 2 && !params->paramFetch)
        {
            ParamExternData *arg = &params->params[1];
            if (!arg->isnull && arg->ptype == INT4OID &&
                list_member_int(cp->custom_private, DatumGetInt32(arg->value)))
            {
                use_v = false;
                s->veto = true;
            }
        }
    }
    if (use_v || LAB_MODE == 4)
	{
		index_endscan(scan);
		u->iss_ScanDesc = NULL;
		if (use_v)
			s->chosen = lab_open(s, true);
	}
	s->setup_b = trace ? lab_buffers() - start - s->probe_b : 0;
}

static TupleTableSlot *
lab_exec(CustomScanState *css)
{
	LabDispatch *s = (LabDispatch *) css;

	if (!s->chosen)
	{
		MemoryContext old = MemoryContextSwitchTo(css->ss.ps.state->es_query_cxt);

		lab_select(s);
		MemoryContextSwitchTo(old);
	}
	if (s->empty)
		return ExecClearTuple(css->ss.ps.ps_ResultTupleSlot);
	return ExecProcNode((PlanState *) s->chosen);
}

static void
lab_end(CustomScanState *css)
{
	ListCell   *lc;

	foreach(lc, css->custom_ps)
		ExecEndNode((PlanState *) lfirst(lc));
}

static void
lab_rescan(CustomScanState *css)
{
	LabDispatch *s = (LabDispatch *) css;

	/* No correlated paths. A rescan within one execution keeps its route. */
	if (s->chosen)
		ExecReScan((PlanState *) s->chosen);
	s->empty = false;
}

static void
lab_explain(CustomScanState *css, List *ancestors, ExplainState *es)
{
	LabDispatch *s = (LabDispatch *) css;

	ExplainPropertyBool("MCV veto", s->veto, es);
    ExplainPropertyText("Route", !s->chosen ? "unset" : s->chosen == s->u ? "U" : "V", es);
	ExplainPropertyInteger("First TIDs", NULL, s->tids, es);
	ExplainPropertyInteger("Endpoint distance", NULL, s->span, es);
	ExplainPropertyInteger("Probe B", NULL, s->probe_b, es);
	ExplainPropertyInteger("Switch B", NULL, s->setup_b, es);
}

static const CustomExecMethods lab_exec_methods = {
	.CustomName = "LabBatch",
	.BeginCustomScan = lab_begin,
	.ExecCustomScan = lab_exec,
	.EndCustomScan = lab_end,
	.ReScanCustomScan = lab_rescan,
	.ExplainCustomScan = lab_explain
};

static Node *
lab_create(CustomScan *plan)
{
	LabDispatch *s = palloc0_object(LabDispatch);

	NodeSetTag(&s->css, T_CustomScanState);
	s->css.methods = &lab_exec_methods;
	return (Node *) s;
}

extern const CustomScanMethods lab_dispatch_methods;
const CustomScanMethods lab_dispatch_methods = {
	.CustomName = "LabBatch",
	.CreateCustomScanState = lab_create
};
