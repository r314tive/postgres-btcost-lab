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
	bool        veto;
    Oid         candidate_oid;
    int32       candidate_ver;
    IndexScanInstrumentation counter;
    int         vtids;
    int         confidence;
    const char *why;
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
		lab_open(s, false);
}

/* Observe the engine's first batch. Keep the chosen scan positioned so
 * that IndexNext consumes this batch, including any posting-list entries. */
static int
k_first(IndexScanState *node, EState *estate, LabDispatch *s, bool inspect)
{
	IndexScanDesc scan;
	BatchRingItemPos *pos;
	IndexScanBatch b;

	if (node->iss_NumRuntimeKeys && !node->iss_RuntimeKeysReady)
		ExecReScan((PlanState *) node);
	scan = index_beginscan(node->ss.ss_currentRelation, node->iss_RelationDesc,
						   false, estate->es_snapshot, node->iss_Instrument,
						   node->iss_NumScanKeys, 0,
						   ScanRelIsReadOnly(&node->ss) ? SO_HINT_REL_READ_ONLY : SO_NONE);
	node->iss_ScanDesc = scan;
	index_rescan(scan, node->iss_ScanKeys, node->iss_NumScanKeys, NULL, 0);
	if (!scan->usebatchring)
		return -1;
	pos = &scan->batchringbuf.scanPos;
	b = tableam_index_fetch_next_batch(scan, ForwardScanDirection, NULL, pos);
	if (!b)
		return 0;
	tableam_index_scanpos_nextbatch(scan, ForwardScanDirection, b);
	pos->item = b->firstItem - 1;
	if (inspect)
	{
		BlockNumber lo = ItemPointerGetBlockNumber(&b->items[b->firstItem].tableTid);
		BlockNumber hi = ItemPointerGetBlockNumber(&b->items[b->lastItem].tableTid);

		s->span = hi >= lo ? (int64) hi - lo : (int64) lo - hi;
	}
	return b->lastItem - b->firstItem + 1;
}

/* Lab only. No relation, snapshot or executor pointers persist across queries.
 * Each veto is limited to 31 more qualified encounters with the same key.
 * Inaccurate feedback can only cause a return to the original plan. */
static struct {
    Oid oid;
    int32 ver;
    int remaining;
} k_negative;

static void
k_backoff(LabDispatch *s)
{
    if (OidIsValid(s->candidate_oid))
    {
        k_negative.oid = s->candidate_oid;
        k_negative.ver = s->candidate_ver;
        k_negative.remaining = 31;
    }
}

/* Speculation affects route only. Keep the alternate's exact parameters in a
 * single slot scoped to the current transaction. Never cache tuples or plans. */
#include "utils/memutils.h"

typedef struct KLease
{
	MemoryContextCallback cleanup;
	Oid u;
	Oid v;
	int32 ver;
	int len;
	char code[96];
	TransactionId xmin;
	TransactionId xmax;
	CommandId cid;
	uint64 completions;
	int left;
} KLease;

static KLease *k_lease;

static void
k_forget(void *arg)
{
	if (k_lease == arg)
		k_lease = NULL;
}

static bool
k_touch(LabDispatch *s, bool save)
{
	CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
	EState *estate = s->css.ss.ps.state;
	Snapshot snapshot = estate->es_snapshot;
	ParamListInfo params = estate->es_param_list_info;
	ParamExternData *pa;
	text *code;
	int len;
	Oid u, v;
	int32 ver;

	if (!save && (!k_lease || k_lease->left <= 0))
		return false;
	if (!params || params->numParams != 2 || params->paramFetch)
		return false;
	pa = params->params;
	if (pa[0].isnull || pa[1].isnull || pa[0].ptype != TEXTOID || pa[1].ptype != INT4OID)
		return false;
	code = (text *) DatumGetPointer(pa[0].value);
	if (VARATT_IS_EXTENDED(code))
		return false;
	len = VARSIZE_ANY_EXHDR(code);
	if (len < 1 || len > sizeof(k_lease->code))
		return false;
	ver = DatumGetInt32(pa[1].value);
	u = linitial_node(IndexScan,cp->custom_plans)->indexid;
	v = lsecond_node(IndexScan,cp->custom_plans)->indexid;
	if (save)
	{
		if (!k_lease)
		{
			k_lease = MemoryContextAllocZero(TopTransactionContext, sizeof(*k_lease));
			k_lease->cleanup.func = k_forget;
			k_lease->cleanup.arg = k_lease;
			MemoryContextRegisterResetCallback(TopTransactionContext, &k_lease->cleanup);
		}
		k_lease->u = u;
		k_lease->v = v;
		k_lease->ver = ver;
		k_lease->len = len;
		memcpy(k_lease->code, VARDATA_ANY(code), len);
		k_lease->xmin = snapshot->xmin;
		k_lease->xmax = snapshot->xmax;
		k_lease->cid = snapshot->curcid;
		k_lease->completions = snapshot->snapXactCompletionCount;
		k_lease->left = 7;
		return false;
	}
	if (k_lease->u == u && k_lease->v == v && k_lease->ver == ver &&
		k_lease->len == len && snapshot->xmin == k_lease->xmin &&
		snapshot->xmax == k_lease->xmax && snapshot->curcid == k_lease->cid &&
		snapshot->snapXactCompletionCount == k_lease->completions &&
		memcmp(k_lease->code, VARDATA_ANY(code), len) == 0)
	{
		k_lease->left--;
		return true;
	}
	return false;
}
static void
lab_select(LabDispatch *s)
{
	EState *estate = s->css.ss.ps.state;
	bool trace = s->css.ss.ps.instrument != NULL;
	int64 start = trace ? lab_buffers() : 0;
	bool use_v = false;

	s->chosen = s->u;
	s->confidence = -1;
	s->vtids = -1;
	s->why = "native";
	if (K_MODE == 4 || !ScanDirectionIsForward(estate->es_direction) ||
		estate->es_epq_active || estate->es_snapshot->snapshot_type != SNAPSHOT_MVCC)
		return;
	if (k_touch(s, false))
	{
		s->chosen = lab_open(s, true);
		s->why = "bounded reuse V";
		return;
	}
	s->tids = k_first(s->u, estate, s, trace);
	s->probe_b = trace ? lab_buffers() - start : 0;
	if (s->tids <= 1)
	{
		s->why = "small or unavailable U";
		s->empty = s->tids == 0;
		return;
	}
#if K_MODE == 2
	{
		CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
		ParamListInfo params = estate->es_param_list_info;

		use_v = true;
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
		s->why = use_v ? "MCV permits V" : "MCV veto";
	}
#else
#if K_MODE == 3 || K_MODE == 5
	if (!k_worth_probe(s->tids))
	{
		s->why = "abstain before V";
		return;
	}
#endif
	{
		CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
		ParamListInfo params = estate->es_param_list_info;

		if (params && params->numParams >= 2 && !params->paramFetch)
		{
			ParamExternData *arg = &params->params[1];

			if (!arg->isnull && arg->ptype == INT4OID)
			{
				s->candidate_ver = DatumGetInt32(arg->value);
				s->candidate_oid = lsecond_node(IndexScan, cp->custom_plans)->indexid;
				if (cp->custom_private && list_member_int(cp->custom_private, s->candidate_ver))
				{
					s->veto = true;
					s->why = "abstain on frequent value";
					return;
				}
				if (k_negative.remaining > 0 && k_negative.oid == s->candidate_oid &&
					k_negative.ver == s->candidate_ver)
				{
					k_negative.remaining--;
					s->why = "recent negative evidence";
					return;
				}
			}
		}
	}
	/* Count primitive searches in the normal path as well as EXPLAIN. */
	lab_open(s, true);
	if (s->v->iss_Instrument == NULL)
		s->v->iss_Instrument = &s->counter;
	s->vtids = k_first(s->v, estate, s, false);
	if (s->vtids > 0)
	{
#if K_MODE == 3 || K_MODE == 5
		s->confidence = k_score(s->tids, s->vtids);
		use_v = s->confidence >= K_THRESHOLD;
		s->why = use_v ? "confident V" : "abstain after V";
		if (use_v)
		{
			IndexScanDesc scan = s->v->iss_ScanDesc;
			BatchRingItemPos *pos = &scan->batchringbuf.scanPos;
			IndexScanBatch first = tableam_index_batch(scan, pos->batch);

			/* Don't advance scanPos or discard the first batch. On success
			 * the AM certifies the end; otherwise abandon V altogether. */
			if (!first->knownEndForward &&
				(tableam_index_batch_full(scan) ||
				 tableam_index_fetch_next_batch(scan, ForwardScanDirection,
												first, pos) != NULL))
			{
				use_v = false;
				s->why = "extra V batch";
			}
		}
		if (!use_v)
			k_backoff(s);
#else
		use_v = true;
		s->why = "training V";
#endif
	}
	else
		s->why = "empty or unavailable V";
#endif
	if (use_v)
	{
		index_endscan(s->u->iss_ScanDesc);
		s->u->iss_ScanDesc = NULL;
		s->chosen = lab_open(s, true);
	}
	else if (s->v && s->v->iss_ScanDesc)
	{
		index_endscan(s->v->iss_ScanDesc);
		s->v->iss_ScanDesc = NULL;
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
	{
		TupleTableSlot *slot = ExecProcNode((PlanState *) s->chosen);

		if (TupIsNull(slot) && s->chosen == s->v && s->vtids > 0)
		{
			if (s->v->iss_Instrument->nsearches > 4)
				k_backoff(s);
			else if (s->v->iss_Instrument->nsearches <= 2 &&
					 s->tids >= 896 && s->vtids <= 16)
				(void) k_touch(s, true);
		}
		return slot;
	}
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

	ExplainPropertyText("Native route", "U", es);
    ExplainPropertyText("Decision", s->why ? s->why : "not executed", es);
    ExplainPropertyInteger("V TIDs", NULL, s->vtids, es);
    ExplainPropertyInteger("Confidence bp", NULL, s->confidence, es);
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
