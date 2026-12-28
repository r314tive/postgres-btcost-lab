"""Parameter-sensitive generic path. The alternatives already carry both SQL quals."""
from pathlib import Path
import hashlib
if __package__:
    from . import resident_plugin as base
else:import resident_plugin as base
DISPATCH=r'''
#include "nodes/extensible.h"
#include "utils/datum.h"
#include "commands/explain.h"
#include "commands/explain_format.h"
#include "executor/executor.h"
#include "catalog/pg_type_d.h"
#include "access/htup_details.h"

typedef struct ChoiceState
{
    CustomScanState node;
    PlanState *child;
    int x,y,chosen;
} ChoiceState;
static const CustomExecMethods mux_exec;
static const CustomScanMethods mux_scan;
static const CustomPathMethods mux_path;

/* Lab: deterministic C collation, no nulls in the fixture, stats refreshed. */
static List *
profile(PlannerInfo *root, Index rti, int col, Oid type, int n)
{
    VariableStatData data={0};
    bool def;
    AttStatsSlot ss;
    double ndv, sum=0;
    List *values=NIL;
    int cnt=0;
    examine_variable(root,(Node*)makeVar(rti,col,type,-1,type==TEXTOID?DEFAULT_COLLATION_OID:InvalidOid,0),rti,&data);
    ndv=Max(1,rint(get_variable_numdistinct(&data,&def)));
    if (!data.acl_ok || !HeapTupleIsValid(data.statsTuple))
        elog(ERROR,"statistics not accessible");
    if (get_attstatsslot(&ss,data.statsTuple,STATISTIC_KIND_MCV,InvalidOid,
                          ATTSTATSSLOT_VALUES|ATTSTATSSLOT_NUMBERS))
    {
        if (ss.valuetype!=type || ss.nvalues!=ss.nnumbers) elog(ERROR,"bad lab stats");
        cnt=Min(32,ss.nvalues);
        for (int j=0;j<cnt;j++)
        {
            Datum value=type==TEXTOID?PointerGetDatum(DatumGetTextPCopy(ss.values[j])):ss.values[j];
            Const *v=makeConst(type,-1,type==TEXTOID?DEFAULT_COLLATION_OID:InvalidOid,
                                type==TEXTOID?-1:8,value,false,type==INT8OID);
            sum+=ss.numbers[j];
            values=lappend(values,list_make2(v,makeInteger((int)clamp_row_est(ss.numbers[j]*(double)n))));
        }
        free_attstatsslot(&ss);
    }
    ReleaseVariableStats(data);
    return lcons(makeInteger((int)clamp_row_est(n*Max(0.,1.-sum)/Max(1.,ndv-cnt))),values);
}

static int
frequency(List *stats, ParamExternData *d)
{
    ListCell *lc;
    if (d->isnull) return 1;
    for_each_from(lc,stats,1)
    {
        List *pair=lfirst(lc);
        Const *v=linitial_node(Const,pair);
        if (v->consttype==TEXTOID)
        {
            if (DatumGetBool(DirectFunctionCall2Coll(texteq,DEFAULT_COLLATION_OID,d->value,v->constvalue)))
                return intVal(lsecond(pair));
        }
        else if (DatumGetInt64(d->value)==DatumGetInt64(v->constvalue))
            return intVal(lsecond(pair));
    }
    return intVal(linitial(stats));
}

static int
winner(List *sizes,int x,int y,int mode)
{
    double n=intVal(list_nth(sizes,0)), T=intVal(list_nth(sizes,1));
    double A=intVal(list_nth(sizes,2)), I=intVal(list_nth(sizes,3));
    double D=intVal(list_nth(sizes,4));
    double cap=tbm_calculate_entries((Size)work_mem*1024);
    double z=clamp_row_est((double)x*y/n);
    int which=0;
    double best=0;
    if (mode==20)
        return x<=y ? 1 : 2;
    for (int j=1;j<=7;j++)
    {
        double cost=price_path(j,trace_beta,n,T,A,I,D,x,y,z,cap);
        if (!which || cost<best) { best=cost; which=j; }
    }
    return which;
}

static Node *
new_choice(CustomScan *plan)
{
    ChoiceState *c=palloc0(sizeof(ChoiceState));
    NodeSetTag(&c->node,T_CustomScanState);
    c->node.methods=&mux_exec;
    return (Node *)c;
}
static void
begin_choice(CustomScanState *node,EState *estate,int eflags)
{
    ChoiceState *c=(ChoiceState *)node;
    CustomScan *plan=(CustomScan *)node->ss.ps.plan;
    ParamListInfo p=estate->es_param_list_info;
    List *data=plan->custom_private;
    if (!p || p->numParams!=2 || p->paramFetch || p->params[0].ptype!=TEXTOID ||
        p->params[1].ptype!=INT8OID || (eflags&EXEC_FLAG_BACKWARD))
        elog(ERROR,"requires the two fixed lab parameters");
    c->x=frequency(linitial(data),&p->params[0]);
    c->y=frequency(lsecond(data),&p->params[1]);
    c->chosen=winner(lthird(data),c->x,c->y,intVal(lfourth(data)));
    c->child=ExecInitNode(list_nth(plan->custom_plans,c->chosen-1),estate,eflags);
    node->custom_ps=list_make1(c->child);
}
static TupleTableSlot *
read_choice(CustomScanState *node)
{
    return ExecProcNode(((ChoiceState*)node)->child);
}
static void
end_choice(CustomScanState *node)
{
    ExecEndNode(((ChoiceState*)node)->child);
}
static void
again_choice(CustomScanState *node)
{
    ExecReScan(((ChoiceState*)node)->child);
}
static void
explain_choice(CustomScanState *node,List *ancestors,ExplainState *es)
{
    ChoiceState *c=(ChoiceState*)node;
    CustomScan *plan=(CustomScan *)node->ss.ps.plan;
    List *sizes=lthird(plan->custom_private);
    ExplainPropertyInteger("Menu",NULL,list_length(plan->custom_plans),es);
    ExplainPropertyInteger("Selected",NULL,c->chosen,es);
    ExplainPropertyInteger("A estimate",NULL,c->x,es);
    ExplainPropertyInteger("I estimate",NULL,c->y,es);
    ExplainPropertyInteger("Groups",NULL,intVal(list_nth(sizes,4)),es);
}
static Plan *
build_choice(PlannerInfo *root,RelOptInfo *rel,CustomPath *path,List *tlist,List *clauses,List *children)
{
    CustomScan *node=makeNode(CustomScan);
    Plan *first=linitial(children);
    TargetEntry *te;
    if (list_length(tlist)!=1 || list_length(first->targetlist)!=1 || list_length(clauses)!=2)
        elog(ERROR,"laboratory projection only");
    te=linitial_node(TargetEntry,tlist);
    if (!IsA(te->expr,Var)||((Var*)te->expr)->varattno!=1)
        elog(ERROR,"lab returns id only");
    node->scan.plan.targetlist=tlist;
    node->scan.scanrelid=0;
    node->custom_scan_tlist=copyObject(first->targetlist);
    node->custom_plans=children;
    node->custom_private=path->custom_private;
    node->methods=&mux_scan;
    return &node->scan.plan;
}
static const CustomExecMethods mux_exec={
    .CustomName="LabChoice",.BeginCustomScan=begin_choice,.ExecCustomScan=read_choice,
    .EndCustomScan=end_choice,.ReScanCustomScan=again_choice,.ExplainCustomScan=explain_choice
};
static const CustomScanMethods mux_scan={.CustomName="LabChoice",.CreateCustomScanState=new_choice};
static const CustomPathMethods mux_path={.CustomName="LabChoice",.PlanCustomPath=build_choice};
static Path *
choice_path(PlannerInfo *root, RelOptInfo *rel, Index rti, IndexPath **arms, int mode)
{
    CustomPath *path=makeNode(CustomPath);
    VariableStatData data={0};
    List *choices=list_make2(arms[0],arms[1]);
    List *sizes;
    bool def;
    int n=(int)Max(1,rel->tuples), ndv, usual;
    Path *estimate;
    if (mode!=20)
    {
        for (int j=0;j<4;j++)
        {
            Path *qual;
            if (j<2) qual=(Path *)arms[j];
            else qual=(Path *)create_bitmap_and_path(root,rel,list_make2(arms[j-2],arms[3-j]));
            choices=lappend(choices,create_bitmap_heap_path(root,rel,qual,NULL,1.0,0));
        }
        choices=lappend(choices,create_seqscan_path(root,rel,NULL,0));
    }
    examine_variable(root,(Node*)makeVar(rti,2,INT4OID,-1,InvalidOid,0),rti,&data);
    ndv=(int)Max(1,rint(get_variable_numdistinct(&data,&def)));
    ReleaseVariableStats(data);
    sizes=list_make5(makeInteger(n),makeInteger(rel->pages),makeInteger(arms[0]->indexinfo->pages),
                     makeInteger(arms[1]->indexinfo->pages),makeInteger(ndv));
    usual=winner(sizes,(int)clamp_row_est(n*arms[0]->indexselectivity),
                        (int)clamp_row_est(n*arms[1]->indexselectivity),mode);
    estimate=list_nth(choices,usual-1);
    path->path.pathtype=T_CustomScan;
    path->path.parent=rel;
    path->path.pathtarget=rel->reltarget;
    path->path.rows=rel->rows;
    path->path.startup_cost=estimate->startup_cost;
    path->path.total_cost=estimate->total_cost;
    path->methods=&mux_path;
    path->custom_paths=choices;
    path->custom_private=list_make4(profile(root,rti,3,TEXTOID,n),profile(root,rti,1,INT8OID,n),
                                    sizes,makeInteger(mode));
    return (Path *)path;
}
'''
def source():
    code=base.source().replace('PG_MODULE_MAGIC;','#include "catalog/pg_collation_d.h"\n'+DISPATCH+'\nPG_MODULE_MAGIC;')
    before='    if (pick>=8)\n        order=choose_path('
    assert code.count(before)==1
    code=code.replace(before,'''    if (pick>=20)
    {
        if (list_length(root->parse->rtable)!=1 || root->parse->hasSubLinks ||
            root->parse->hasAggs || root->parse->hasWindowFuncs ||
            list_length(root->parse->targetList)!=1 || root->parse->sortClause!=NIL ||
            root->parse->limitCount || root->parse->limitOffset || rel->tuples>1000000)
            elog(ERROR,"wrong dispatch query");
        for (int j=0;j<2;j++)
        {
            IndexClause *ic=linitial_node(IndexClause,arms[j]->indexclauses);
            Node *rhs=lsecond(((OpExpr *)ic->rinfo->clause)->args);
            if (IsA(rhs,Const)) return;
            if (!IsA(rhs,Param) || ((Param *)rhs)->paramkind!=PARAM_EXTERN ||
                ((Param *)rhs)->paramid!=j+1 || ((Param *)rhs)->paramtype!=(j?INT8OID:TEXTOID))
                elog(ERROR,"bad lab parameter binding");
        }
        take=choice_path(root,rel,rti,arms,pick);
        rel->partial_pathlist=NIL;
        rel->pathlist=list_make1(take);
        return;
    }
'''+before)
    return code.replace('0,0,19,PGC_SUSET','0,0,21,PGC_SUSET').replace(
        '    set_rel_pathlist_hook=only_path;','    RegisterCustomScanMethods(&mux_scan);\n    set_rel_pathlist_hook=only_path;')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
