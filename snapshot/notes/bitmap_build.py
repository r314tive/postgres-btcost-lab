"""Test-only path forcing for one equality on each of two specific btrees."""
from pathlib import Path
import subprocess as sp,hashlib
source=r'''
#include "postgres.h"
#include "fmgr.h"
#include "access/stratnum.h"
#include "catalog/pg_am_d.h"
#include "catalog/pg_class.h"
#include "catalog/pg_namespace_d.h"
#include "catalog/pg_opfamily_d.h"
#include "catalog/pg_type_d.h"
#include "miscadmin.h"
#include "nodes/pathnodes.h"
#include "optimizer/pathnode.h"
#include "optimizer/paths.h"
#include "utils/guc.h"
#include "utils/lsyscache.h"

PG_MODULE_MAGIC;
static int pick;
static void
only_path(PlannerInfo *root, RelOptInfo *rel, Index rti, RangeTblEntry *rte)
{
    IndexOptInfo *ix[2] = {NULL, NULL};
    IndexPath *arms[2] = {NULL, NULL};
    ListCell *lc;
    Path *take;

    if (!pick)
        return;
    if (!superuser() || root->parse->commandType!=CMD_SELECT ||
        root->parse->hasRowSecurity || root->parse->rowMarks!=NIL ||
        root->parse->hasModifyingCTE ||
        rte->rtekind!=RTE_RELATION || rte->relkind!=RELKIND_RELATION ||
        rte->securityQuals!=NIL || rel->reloptkind!=RELOPT_BASEREL ||
        rel->lateral_relids || list_length(rel->baserestrictinfo)!=2 ||
        list_length(rel->indexlist)!=2 || get_rel_namespace(rte->relid)!=PG_PUBLIC_NAMESPACE ||
        strcmp(get_rel_name(rte->relid),"t"))
        elog(ERROR,"lab only: wrong query");
    foreach(lc,rel->indexlist)
    {
        IndexOptInfo *idx=lfirst_node(IndexOptInfo,lc);
        int j = idx->ncolumns-1;
        if (j<0 || j>1 || ix[j]!=NULL || idx->nkeycolumns!=idx->ncolumns ||
            idx->indexprs!=NIL || idx->indpred!=NIL || idx->hypothetical ||
            idx->disabled || idx->relam!=BTREE_AM_OID || !idx->amhasgetbitmap ||
            idx->indexkeys[j]!=(j?1:3) || (j && idx->indexkeys[0]!=2) ||
            idx->opfamily[j]!=(j?INTEGER_BTREE_FAM_OID:TEXT_BTREE_FAM_OID) ||
            idx->opcintype[j]!=(j?INT8OID:TEXTOID) ||
            strcmp(get_rel_name(idx->indexoid),j?"t_by_id":"t_a"))
            elog(ERROR,"lab only: wrong index");
        ix[j]=idx;
    }
    foreach(lc,rel->baserestrictinfo)
    {
        RestrictInfo *ri=lfirst_node(RestrictInfo,lc);
        OpExpr *op;
        Var *v;
        IndexClause *ic;
        int j;
        if (ri->security_level || !IsA(ri->clause,OpExpr))
            elog(ERROR,"lab only: wrong restriction");
        op=(OpExpr *)ri->clause;
        if (list_length(op->args)!=2 || !IsA(linitial(op->args),Var) ||
            !(IsA(lsecond(op->args),Param)||IsA(lsecond(op->args),Const)))
            elog(ERROR,"lab only: wrong arguments");
        v=linitial_node(Var,op->args);
        j=v->varattno==1;
        if (arms[j] || v->varno!=rti || v->varattno!=ix[j]->indexkeys[j] ||
            op->inputcollid!=ix[j]->indexcollations[j] ||
            get_op_opfamily_strategy(op->opno,ix[j]->opfamily[j])!=BTEqualStrategyNumber)
            elog(ERROR,"lab only: wrong condition");
        ic=makeNode(IndexClause);
        ic->rinfo=ri;
        ic->indexquals=list_make1(ri);
        ic->indexcol=j;
        arms[j]=create_index_path(root,ix[j],list_make1(ic),NIL,NIL,NIL,
                                  ForwardScanDirection,false,NULL,1.0,false);
    }
    if (pick==7)
        take=create_seqscan_path(root,rel,NULL,0);
    else if (pick<=2)
        take=(Path *)arms[pick-1];
    else
    {
        Path *qual;
        if (pick<=4)
            qual=(Path *)arms[pick-3];
        else
        {
            int first=pick==6;
            qual=(Path *)create_bitmap_and_path(root,rel,list_make2(arms[first],arms[1-first]));
        }
        take=(Path *)create_bitmap_heap_path(root,rel,qual,NULL,1.0,0);
    }
    rel->partial_pathlist=NIL;
    rel->pathlist=list_make1(take);
}
void
_PG_init(void)
{
    if (!superuser() || set_rel_pathlist_hook)
        elog(ERROR,"isolated lab only");
    DefineCustomIntVariable("lab.path","Test path only",NULL,&pick,0,0,7,PGC_SUSET,0,NULL,NULL,NULL);
    set_rel_pathlist_hook=only_path;
}
'''
def build(block):
    h=Path.home()/f'b{block}'/'inst'
    out=h/'lib/postgresql/bt_bitmap.so'
    sp.run(['cc','-shared','-fPIC','-O2','-Wall','-Werror=implicit-function-declaration','-I'+str(h/'include/postgresql/server'),'-o',out,'-xc','-'],input=source,text=True,check=True)
    print(block,hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':
    for n in (8,32):build(n)
