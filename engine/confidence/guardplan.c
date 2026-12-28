#include "access/htup_details.h"
#include "catalog/pg_type_d.h"
#include "catalog/pg_statistic.h"
#include "utils/syscache.h"
#include "catalog/pg_am.h"
#include "utils/fmgroids.h"
#include "utils/guc.h"
#include "utils/plancache.h"

extern IndexPath *lab_plain_path(PlannerInfo *root, RelOptInfo *rel, IndexOptInfo *ix);
extern const CustomScanMethods lab_dispatch_methods;

/* Narrow eligibility. Both alternatives are normal planner-built scans of
 * the same heap. Nothing in the selector knows the parameter values at plan
 * time. The application name is a deliberate lab-only opt-in. */
static Plan *
lab_dispatch_plan(PlannerInfo *root, Plan *plan)
{
	Query	   *q = root->parse;
	IndexScan  *initial;
	RelOptInfo *rel;
	IndexOptInfo *u = NULL;
	IndexOptInfo *v = NULL;
	IndexPath  *other;
	Plan	   *alt;
	CustomScan *cs;
	ListCell   *lc;
	int			keys = 0;

	if (plan_cache_mode != PLAN_CACHE_MODE_FORCE_GENERIC_PLAN ||
		!application_name || strcmp(application_name, "btprobe") != 0 ||
		!IsA(plan, IndexScan) || root->parent_root != NULL ||
		q->commandType != CMD_SELECT || list_length(q->rtable) != 1 ||
		q->hasRowSecurity || q->hasSubLinks || q->rowMarks != NIL ||
		q->sortClause != NIL || q->limitCount || q->limitOffset ||
		q->hasTargetSRFs || q->hasModifyingCTE || q->cteList != NIL ||
		plan->parallel_aware || plan->initPlan || plan->lefttree || plan->righttree)
		return plan;
	initial = (IndexScan *) plan;
	rel = root->simple_rel_array[initial->scan.scanrelid];
	if (!rel || rel->reloptkind != RELOPT_BASEREL ||
		get_rel_relam(planner_rt_fetch(rel->relid, root)->relid) != HEAP_TABLE_AM_OID ||
		list_length(rel->baserestrictinfo) != 2 || list_length(rel->indexlist) != 2 ||
		initial->indexorderby || ScanDirectionIsBackward(initial->indexorderdir))
		return plan;
	foreach(lc, plan->targetlist)
	{
		TargetEntry *tle = lfirst_node(TargetEntry, lc);

		if (!IsA(tle->expr, Var) || ((Var *) tle->expr)->varattno <= 0)
			return plan;
	}
	foreach(lc, rel->baserestrictinfo)
	{
		RestrictInfo *ri = lfirst_node(RestrictInfo, lc);
		OpExpr	   *op;
		Var		   *lhs;
		Param	   *rhs;

		if (!IsA(ri->clause, OpExpr) || ri->pseudoconstant || ri->security_level)
			return plan;
		op = (OpExpr *) ri->clause;
		if (list_length(op->args) != 2 || !IsA(linitial(op->args), Var) ||
			!IsA(lsecond(op->args), Param))
			return plan;
		lhs = linitial_node(Var, op->args);
		rhs = lsecond_node(Param, op->args);
		if (rhs->paramkind != PARAM_EXTERN || lhs->varno != rel->relid)
			return plan;
		if (lhs->varattno == 2 && rhs->paramid == 1 && get_opcode(op->opno) == F_TEXTEQ)
			keys |= 1;
		if (lhs->varattno == 3 && rhs->paramid == 2 && get_opcode(op->opno) == F_INT4EQ)
			keys |= 2;
	}
	if (keys != 3)
		return plan;
	foreach(lc, rel->indexlist)
	{
		IndexOptInfo *ix = lfirst_node(IndexOptInfo, lc);

		if (ix->relam != BTREE_AM_OID || ix->indpred || ix->indexprs ||
			ix->ncolumns != ix->nkeycolumns)
			return plan;
		if (ix->unique && ix->nkeycolumns == 1 && ix->indexkeys[0] == 2)
			u = ix;
		if (!ix->unique && ix->nkeycolumns == 2 &&
			ix->indexkeys[0] == 1 && ix->indexkeys[1] == 3)
			v = ix;
	}
	if (!u || !v || (initial->indexid != u->indexoid && initial->indexid != v->indexoid))
		return plan;
	/* If the built-in planner chose V or a different access method, leave
	 * the whole plan untouched. No synthesized "fallback" path. */
	if (initial->indexid != u->indexoid)
		return plan;
	/* Training uses a single tenant. Skip scans across many prefixes can
	 * return a tiny, unrepresentative first batch. Abstain at plan time. */
	{
		HeapTuple t = SearchSysCache3(STATRELATTINH,
			ObjectIdGetDatum(planner_rt_fetch(rel->relid,root)->relid),
			Int16GetDatum(1), BoolGetDatum(false));
		bool single;

		if (!HeapTupleIsValid(t))
			return plan;
		single = ((Form_pg_statistic) GETSTRUCT(t))->stadistinct == 1.0;
		ReleaseSysCache(t);
		if (!single)
			return plan;
	}
	other = lab_plain_path(root, rel, initial->indexid == u->indexoid ? v : u);
	if (!other)
		return plan;
	alt = (Plan *) create_indexscan_plan(root, other, copyObject(plan->targetlist),
									   other->indexinfo->indrestrictinfo, false);
    cs = makeNode(CustomScan);
    if (K_MODE == 5)
    {
        HeapTuple t = SearchSysCache3(STATRELATTINH,
            ObjectIdGetDatum(planner_rt_fetch(rel->relid,root)->relid),
            Int16GetDatum(3), BoolGetDatum(false));
        if (HeapTupleIsValid(t))
        {
            AttStatsSlot slot;
            if (get_attstatsslot(&slot,t,STATISTIC_KIND_MCV,InvalidOid,
                                ATTSTATSSLOT_VALUES | ATTSTATSSLOT_NUMBERS))
            {
                if (slot.valuetype == INT4OID)
                    for (int j=0; j<slot.nvalues && j<slot.nnumbers; ++j)
                        if (slot.numbers[j] * rel->tuples > 128.0)
                            cs->custom_private = lappend_int(cs->custom_private,
                                DatumGetInt32(slot.values[j]));
                free_attstatsslot(&slot);
            }
            ReleaseSysCache(t);
        }
    }
	cs->methods = &lab_dispatch_methods;
	cs->scan.scanrelid = initial->scan.scanrelid;
	cs->custom_relids = bms_make_singleton(rel->relid);
	cs->scan.plan.targetlist = copyObject(plan->targetlist);
	cs->scan.plan.startup_cost = plan->startup_cost;
	cs->scan.plan.total_cost = plan->total_cost;
	cs->scan.plan.plan_rows = plan->plan_rows;
	cs->scan.plan.plan_width = plan->plan_width;
	cs->custom_plans = initial->indexid == u->indexoid ?
		list_make2(plan, alt) : list_make2(alt, plan);
	return &cs->scan.plan;
}
