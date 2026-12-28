"""One-sided exception to an already selected generic plan in a private VM.
Do not store pointers to parameters, the cached plan or the stats slot."""
import hashlib
if __package__:from . import heap_localcost as m
else:import heap_localcost as m
V=['btvalue','btvisitvalue']
HEAD=r'''#include "catalog/pg_statistic.h"
#include "catalog/pg_type_d.h"
#include "utils/fmgroids.h"
#include "utils/fmgrprotos.h"
#include "utils/lsyscache.h"
#include "utils/pg_locale.h"
'''
HELP=r'''/*
 * Private research harness. Guard an otherwise automatic generic plan
 * on a plain two-argument statement. A generic scan driven by a text
 * parameter can be far more expensive on a frequent value than its
 * unknown-parameter selectivity suggests. No plans or values are cached
 * here. Ineligible statements retain the stock choice.
 */
static bool
lab_large_text(CachedPlanSource *source, ParamListInfo params)
{
    CachedPlan *cached = source->gplan;
    PlannedStmt *stmt;
    Plan       *plan;
    RangeTblEntry *rte;
    List       *quals;
    OpExpr     *op;
    Var        *attr;
    Param      *key;
    ParamExternData *arg;
    HeapTuple   tuple;
    AttStatsSlot slot;
    bool        costly = false;

    if (!source->is_valid || !cached || !cached->is_valid ||
        source->num_params != 2 || params->numParams != 2 || params->paramFetch ||
        source->param_types[0] != TEXTOID || source->param_types[1] != INT8OID ||
        list_length(cached->stmt_list) != 1 || !superuser())
        return false;
    stmt = linitial_node(PlannedStmt, cached->stmt_list);
    if (stmt->commandType != CMD_SELECT || stmt->utilityStmt ||
        stmt->hasModifyingCTE || stmt->rowMarks != NIL ||
        list_length(stmt->rtable) != 1 || stmt->subplans != NIL)
        return false;
    plan = stmt->planTree;
    if (!plan || plan->parallel_aware || list_length(plan->qual) != 1)
        return false;
    if (IsA(plan, IndexScan))
        quals = ((IndexScan *) plan)->indexqualorig;
    else if (IsA(plan, BitmapHeapScan) && plan->lefttree &&
             IsA(plan->lefttree, BitmapIndexScan))
        quals = ((BitmapHeapScan *) plan)->bitmapqualorig;
    else
        return false;
    if (list_length(quals) != 1 || !IsA(linitial(quals), OpExpr))
        return false;
    op = linitial_node(OpExpr, quals);
    if (get_opcode(op->opno) != F_TEXTEQ || list_length(op->args) != 2 ||
        !IsA(linitial(op->args), Var) || !IsA(lsecond(op->args), Param) ||
        !OidIsValid(op->inputcollid) ||
        !pg_newlocale_from_collation(op->inputcollid)->deterministic)
        return false;
    attr = linitial_node(Var, op->args);
    key = lsecond_node(Param, op->args);
    if (key->paramkind != PARAM_EXTERN || key->paramid != 1 ||
        key->paramtype != TEXTOID || attr->vartype != TEXTOID ||
        attr->varno != 1 || attr->varattno <= 0 ||
        attr->varcollid != op->inputcollid)
        return false;
    rte = linitial_node(RangeTblEntry, stmt->rtable);
    if (rte->rtekind != RTE_RELATION || rte->securityQuals != NIL)
        return false;
    arg = &params->params[0];
    if (arg->isnull || arg->ptype != TEXTOID || !(arg->pflags & PARAM_FLAG_CONST))
        return false;
    tuple = SearchSysCache3(STATRELATTINH, ObjectIdGetDatum(rte->relid),
                            Int16GetDatum(attr->varattno), BoolGetDatum(false));
    if (!HeapTupleIsValid(tuple))
        return false;
    if (get_attstatsslot(&slot, tuple, STATISTIC_KIND_MCV, op->opno,
                         ATTSTATSSLOT_VALUES | ATTSTATSSLOT_NUMBERS))
    {
        if (slot.nnumbers == slot.nvalues && slot.stacoll == op->inputcollid)
        {
            for (int j = 0; j < slot.nnumbers && slot.numbers[j] > 1.0 / 64; j++)
            {
                if (DatumGetBool(DirectFunctionCall2Coll(texteq, op->inputcollid,
                                                         arg->value, slot.values[j])))
                {
                    costly = true;
                    break;
                }
            }
        }
        free_attstatsslot(&slot);
    }
    ReleaseSysCache(tuple);
    return costly;
}

'''
def patch(raw,suffix=b''):
    assert hashlib.sha256(raw).hexdigest()=='51b5941f39cd91b7de11c9701cd4decfd173a3681f05b2be8c013ea21a84bbaf'
    s=raw.decode()
    code=s.replace('#include "utils/syscache.h"\n','#include "utils/syscache.h"\n'+HEAD)
    pos=code.rindex('/*',0,code.index('static bool\nchoose_custom_plan('))
    code=code[:pos]+HELP.replace('    ','\t')+code[pos:]
    old='\tif (plansource->generic_cost < avg_custom_cost)\n\t\treturn false;'
    assert code.count(old)==1
    code=code.replace(old,old.replace('return false;','return lab_large_text(plansource, boundParams);'))
    return m.diff(s,code,'utils/cache/plancache.c')+suffix
