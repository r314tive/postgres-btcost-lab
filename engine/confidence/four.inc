/* Four positive route decisions, no plan or row data. Transaction local.
 * A matching expired entry is replaced in place. Otherwise use round robin. */
#include "utils/memutils.h"

typedef struct KLease
{
	Oid			u;
	Oid			v;
	int32		ver;
	int			len;
	char		code[96];
	TransactionId xmin;
	TransactionId xmax;
	CommandId	cid;
	uint64		completions;
	int			left;
} KLease;

typedef struct KSlots
{
	MemoryContextCallback cleanup;
	unsigned	cursor;
	KLease		items[4];
} KSlots;

static KSlots *k_slots;

static void
k_forget(void *arg)
{
	if (k_slots == arg)
		k_slots = NULL;
}

static bool
k_touch(LabDispatch *s, bool save)
{
	CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
	EState	   *estate = s->css.ss.ps.state;
	Snapshot	snapshot = estate->es_snapshot;
	ParamListInfo params = estate->es_param_list_info;
	ParamExternData *pa;
	text	   *code;
	int			len;
	Oid			u, v;
	int32		ver;
	KLease	   *kv = NULL;

	if (!save && !k_slots)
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
	if (len < 1 || len > (int) sizeof(kv->code))
		return false;
	ver = DatumGetInt32(pa[1].value);
	u = linitial_node(IndexScan,cp->custom_plans)->indexid;
	v = lsecond_node(IndexScan,cp->custom_plans)->indexid;

	if (!k_slots)
	{
		k_slots = MemoryContextAllocZero(TopTransactionContext, sizeof(*k_slots));
		k_slots->cleanup.func = k_forget;
		k_slots->cleanup.arg = k_slots;
		MemoryContextRegisterResetCallback(TopTransactionContext, &k_slots->cleanup);
	}
	for (int i = 0; i < lengthof(k_slots->items); ++i)
	{
		KLease	   *candidate = &k_slots->items[i];

		if (candidate->ver == ver && candidate->u == u && candidate->v == v &&
			candidate->len == len && memcmp(candidate->code, VARDATA_ANY(code), len) == 0)
		{
			kv = candidate;
			break;
		}
	}
	if (save)
	{
		if (!kv)
			kv = &k_slots->items[k_slots->cursor++ % lengthof(k_slots->items)];
		kv->u = u;
		kv->v = v;
		kv->ver = ver;
		kv->len = len;
		memcpy(kv->code, VARDATA_ANY(code), len);
		kv->xmin = snapshot->xmin;
		kv->xmax = snapshot->xmax;
		kv->cid = snapshot->curcid;
		kv->completions = snapshot->snapXactCompletionCount;
		kv->left = 7;
		return false;
	}
	if (kv && kv->left > 0 && snapshot->xmin == kv->xmin &&
		snapshot->xmax == kv->xmax && snapshot->curcid == kv->cid &&
		snapshot->snapXactCompletionCount == kv->completions)
	{
		kv->left--;
		return true;
	}
	return false;
}
