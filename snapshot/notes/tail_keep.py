"""A bounded materializing alternative to reading the alternate index twice.
Limited to the lab relation, two deterministic equalities, no parallelism/EPQ or volatility."""
import hashlib
if __package__:from . import tail_guard as p
else:import tail_guard as p
RETAIN=r'''
/* Only the alternate branch fetches visible rows. If execution reaches its
 * limit, nothing from this branch has escaped, so it can still be abandoned. */
static int
read_small(ChoiceState *c, EState *estate, CustomScan *plan, int arm, int flags)
{
    IndexScan *idx=list_nth_node(IndexScan,plan->custom_plans,arm-1);
    IndexScanState *node=castNode(IndexScanState,ExecInitNode((Plan *)idx,estate,flags));
    PlanState *ps=&node->ss.ps;
    ExprContext *ctx=ps->ps_ExprContext;
    TupleTableSlot *in=node->ss.ss_ScanTupleSlot;
    int seen=0;
    if (estate->es_epq_active || !ps->qual || !ps->ps_ProjInfo ||
        node->iss_NumScanKeys!=1 || node->iss_NumOrderByKeys || node->iss_ScanDesc ||
        estate->es_direction!=ForwardScanDirection || list_length(idx->scan.plan.qual)!=1)
        elog(ERROR,"lab alternative is not a plain forward equality");
    ExecReScan(ps);
    node->iss_ScanDesc=index_beginscan(node->ss.ss_currentRelation,node->iss_RelationDesc,
                                      false,estate->es_snapshot,node->iss_Instrument,1,0,SO_NONE);
    index_rescan(node->iss_ScanDesc,node->iss_ScanKeys,1,NULL,0);
    for (;;)
    {
        CHECK_FOR_INTERRUPTS();
        ResetExprContext(ctx);
        if (!table_index_getnext_slot(node->iss_ScanDesc,ForwardScanDirection,in)) break;
        if (node->iss_ScanDesc->xs_recheck) elog(ERROR,"exact B-tree equality required");
        if (++seen==17) break;
        ctx->ecxt_scantuple=in;
        if (ExecQual(ps->qual,ctx))
        {
            TupleTableSlot *out=ExecProject(ps->ps_ProjInfo);
            TupleTableSlot *slot=ExecInitExtraTupleSlot(estate,ExecGetResultType(ps),&TTSOpsVirtual);
            ExecCopySlot(slot,out);
            c->saved[c->nkept++]=slot;
        }
    }
    ExecEndNode(ps);
    c->complete=seen<17;
    return seen;
}
'''
def source():
    code=p.source()
    code=code.replace('    int before,','    TupleTableSlot *saved[16];\n    int nkept,cursor;\n    bool complete;\n    int before,')
    code=code.replace('static void\nverify_choice',RETAIN+'\nstatic void\nverify_choice')
    old='''        c->second_seen=prefix_tids(plan,estate,p,other,17);
        if (c->second_seen<17) c->chosen=other;'''
    assert old in code
    code=code.replace(old,'''        if (mode==30)
            c->chosen=other;
        else
        {
            c->second_seen=mode==31 ? read_small(c,estate,plan,other,flags)
                : prefix_tids(plan,estate,p,other,17);
            if (c->second_seen<17) c->chosen=other;
        }''')
    code=code.replace('    c->child=ExecInitNode(','''    if (c->complete) return;
    c->child=ExecInitNode(''')
    code=code.replace('    return ExecProcNode(((ChoiceState*)node)->child);','''    ChoiceState *c=(ChoiceState*)node;
    if (c->complete) return c->cursor<c->nkept ? c->saved[c->cursor++] : NULL;
    return ExecProcNode(c->child);''')
    code=code.replace('    ExecEndNode(((ChoiceState*)node)->child);','    if (((ChoiceState*)node)->child) ExecEndNode(((ChoiceState*)node)->child);')
    code=code.replace('    ExecReScan(((ChoiceState*)node)->child);','''    ChoiceState *c=(ChoiceState*)node;
    if (c->complete) elog(ERROR,"materialized rescan is outside the experiment");
    ExecReScan(c->child);''')
    code=code.replace('    ExplainPropertyInteger("Before",',r'''    ExplainPropertyInteger("Finished",NULL,c->complete,es);
    ExplainPropertyInteger("Retained",NULL,c->nkept,es);
    ExplainPropertyInteger("Before",''')
    assert all(v in code for v in ['if (c->complete) return;','ExecProcNode(c->child)','materialized rescan','0,0,29,PGC_SUSET'])
    return code.replace('0,0,29,PGC_SUSET','0,0,31,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
