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
