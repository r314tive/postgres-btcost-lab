"""Instrument the prepared statement 'probe' after planning, never replan it here."""
import hashlib
CODE=r'''
#include "postgres.h"
#include "fmgr.h"
#include "commands/explain.h"
#include "commands/explain_format.h"
#include "commands/prepare.h"
#include "miscadmin.h"
#include "optimizer/optimizer.h"
#include "utils/plancache.h"

PG_MODULE_MAGIC;
static explain_per_plan_hook_type older;
static void
observe(PlannedStmt *stmt, IntoClause *into, ExplainState *es, const char *sql,
        ParamListInfo params, QueryEnvironment *env)
{
    PreparedStatement *p;
    CachedPlanSource *src;
    if (older)
        (*older)(stmt,into,es,sql,params,env);
    if (!superuser() ||
        (stmt->planOrigin!=PLAN_STMT_CACHE_CUSTOM && stmt->planOrigin!=PLAN_STMT_CACHE_GENERIC))
        return;
    p=FetchPreparedStatement("probe",false);
    if (!p) return;
    src=p->plansource;
    ExplainPropertyText("Origin",stmt->planOrigin==PLAN_STMT_CACHE_CUSTOM ? "C" : "G",es);
    ExplainPropertyInteger("Built",NULL,src->generation,es);
    ExplainPropertyInteger("NC",NULL,src->num_custom_plans,es);
    ExplainPropertyInteger("NG",NULL,src->num_generic_plans,es);
    ExplainPropertyFloat("SumC",NULL,src->total_custom_cost,11,es);
    ExplainPropertyFloat("PriceG",NULL,src->generic_cost,11,es);
    ExplainPropertyFloat("Price",NULL,stmt->planTree->total_cost,11,es);
    ExplainPropertyFloat("Surcharge",NULL,1000.*cpu_operator_cost*(1+list_length(stmt->rtable)),11,es);
    ExplainPropertyInteger("VersionG",NULL,src->gplan ? src->gplan->generation : 0,es);
}
void
_PG_init(void)
{
    if (!superuser()) elog(ERROR,"isolated experiment only");
    older=explain_per_plan_hook;
    explain_per_plan_hook=observe;
}
'''
def source():return CODE
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
