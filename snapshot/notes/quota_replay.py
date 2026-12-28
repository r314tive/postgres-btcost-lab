"""A complete short stream may be evaluated once. Bounds apply to B-tree work only."""
import hashlib
if __package__:from . import quota_plugin as p
else:import quota_plugin as p
MATERIALIZE=r'''
/* Only a complete, untruncated stream under the same MVCC snapshot can be used.
 * Lab relation is heap. Resolve the visible HOT member before fetching its slot.
 * Recheck both the original index qualification and the remaining filter. */
static void
quota_finish(ChoiceState *c, EState *estate, CustomScan *plan, List *data, int flags)
{
    int mode=intVal(lfourth(data));
    int n;
    int64 start;
    IndexScan *idx;
    IndexScanState *node;
    PlanState *ps;
    ExprContext *ctx;
    TupleTableSlot *in;
    Relation heap;
    if (mode<44 || c->q[3] || c->before!=1 || !c->q[1] ||
        estate->es_epq_active || estate->es_direction!=ForwardScanDirection)
        return;
    if (c->chosen==2 && c->second_seen>=0 && c->second_seen<c->limit)
        n=c->second_seen;
    else if (mode>=45 && c->chosen==1 && c->second_seen<0 &&
             c->first_seen>=0 && c->first_seen<c->cap && c->first_seen<=256)
        n=c->first_seen;
    else return;
    if (n>256) elog(ERROR,"unbounded candidate stream");
    c->complete=true;
    if (n==0) return;
    start=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit;
    idx=list_nth_node(IndexScan,plan->custom_plans,c->chosen-1);
    node=castNode(IndexScanState,ExecInitNode((Plan *)idx,estate,flags));
    ps=&node->ss.ps;
    ctx=ps->ps_ExprContext;
    in=node->ss.ss_ScanTupleSlot;
    heap=node->ss.ss_currentRelation;
    if (!ps->qual || !ps->ps_ProjInfo || !node->indexqualorig ||
        node->iss_NumScanKeys!=1 || node->iss_NumOrderByKeys || node->iss_ScanDesc ||
        list_length(idx->scan.plan.qual)!=1)
        elog(ERROR,"expected lab index path");
    for (int j=0;j<n;j++)
    {
        ItemPointerData tid=c->tids[j];
        CHECK_FOR_INTERRUPTS();
        ResetExprContext(ctx);
        ExecClearTuple(in);
        if (!table_fetch_tid(heap,&tid,estate->es_snapshot,NULL)) continue;
        c->visible++;
        if (!ItemPointerEquals(&tid,&c->tids[j])) c->redirect++;
        if (!table_tuple_fetch_row_version(heap,&tid,estate->es_snapshot,in))
            elog(ERROR,"visible tuple disappeared");
        ctx->ecxt_scantuple=in;
        if (ExecQual(node->indexqualorig,ctx) && ExecQual(ps->qual,ctx))
        {
            TupleTableSlot *out=ExecProject(ps->ps_ProjInfo);
            TupleTableSlot *slot=ExecInitExtraTupleSlot(estate,ExecGetResultType(ps),&TTSOpsVirtual);
            ExecCopySlot(slot,out);
            c->saved[c->nkept++]=slot;
        }
    }
    ExecEndNode(ps);
    c->delivery=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit-start;
    c->probe_blocks+=c->delivery;
}
'''
def source():
    code=p.source().replace('    int runs,limit,target,q[12],part[12];','''    ItemPointerData tids[256];
    int runs,limit,target,q[12],part[12],visible,redirect,ipages;
    int64 delivery;''')
    code=code.replace('int cap, ChoiceState *c, int *q)','int cap, ChoiceState *c, int *q, ItemPointerData *out)')
    code=code.replace('        seen++;\n        if (q)','''        if (out && seen<256)
            out[seen]=batch->items[pos->item].tableTid;
        seen++;
        if (q)''')
    code=code.replace('first,c->cap,c,mode>=35 ? c->q : NULL);','first,c->cap,c,mode>=35 ? c->q : NULL,mode>=45 ? c->tids : NULL);')
    code=code.replace('other,c->limit,NULL,mode>=35 ? c->q : NULL);','other,c->limit,NULL,mode>=35 ? c->q : NULL,mode>=44 ? c->tids : NULL);')
    code=code.replace('first,c->cap,NULL,NULL);','first,c->cap,NULL,NULL,NULL);')
    code=code.replace('other,17,NULL,NULL);','other,17,NULL,NULL,NULL);')
    code=code.replace('        c->target=1200+Min(D,10000)', '        if (mode>=46) D=Min(D,Max(2,c->ipages));\n        c->target=1200+Min(D,10000)')
    code=code.replace('mode==41 || mode==43);','mode==41 || mode==43 || mode==47 || mode==49);')
    code=code.replace('    c->q[2]=hard;','''    c->ipages=intVal(list_nth((List *)lthird(data),3));
    if (mode>=44)
    {
        int d=intVal(list_nth((List *)lthird(data),4));
        int expected=Min(2*Min(10000,d)+2,c->ipages);
        c->q[0]=mode<=46 ? 0 : mode<=48 ? Min(384,Max(16,8+(5*expected+3)/4)) : 64;
    }
    c->q[2]=hard;''')
    code=code.replace('static Node *\nnew_choice',MATERIALIZE+'\nstatic Node *\nnew_choice')
    code=code.replace('    quota_choice(c,estate,plan,data,p,eflags);','''    quota_choice(c,estate,plan,data,p,eflags);
    quota_finish(c,estate,plan,data,eflags);''')
    code=code.replace('    ExplainPropertyInteger("Before",',r'''    ExplainPropertyInteger("Delivery",NULL,c->delivery,es);
    ExplainPropertyInteger("Visible",NULL,c->visible,es);
    ExplainPropertyInteger("Redirected",NULL,c->redirect,es);
    ExplainPropertyInteger("I pages",NULL,c->ipages,es);
    ExplainPropertyInteger("Before",''')
    assert all(v in code for v in ['quota_finish(c,','if (out &&','mode==47 || mode==49','0,0,43,PGC_SUSET'])
    return code.replace('0,0,43,PGC_SUSET','0,0,50,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
