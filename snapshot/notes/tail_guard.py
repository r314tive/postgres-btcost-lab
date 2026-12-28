"""Audit two potential point paths by counting a prefix of matching index entries.
No TID from the observation is returned or assumed visible. Children still execute all quals."""
import hashlib
if __package__:from . import tail_plugin as prev
else:import tail_plugin as prev
GUARD=r'''
#include "access/genam.h"
#include "access/tableam.h"
#include "access/tableam_indexscan.h"
#include "utils/fmgroids.h"
#include "access/xact.h"
#include "executor/instrument.h"

static int
prefix_tids(CustomScan *plan, EState *estate, ParamListInfo p, int arm, int cap)
{
    IndexScan *idx=list_nth_node(IndexScan,plan->custom_plans,arm-1);
    Relation heap=ExecGetRangeTableRelation(estate,idx->scan.scanrelid,false);
    Relation rel=index_open(idx->indexid,AccessShareLock);
    ScanKeyData key;
    IndexScanDesc scan;
    int seen=0;
    ScanKeyEntryInitialize(&key,0,arm,BTEqualStrategyNumber,InvalidOid,
                           rel->rd_indcollation[arm-1],arm==1 ? F_TEXTEQ : F_INT8EQ,
                           p->params[arm-1].value);
    scan=index_beginscan(heap,rel,false,estate->es_snapshot,NULL,1,0,SO_NONE);
    index_rescan(scan,&key,1,NULL,0);
    if (!scan->usebatchring) elog(ERROR,"batch B-tree required");
    while (seen<cap)
    {
        BatchRingItemPos *pos=&scan->batchringbuf.scanPos;
        IndexScanBatch batch;
        CHECK_FOR_INTERRUPTS();
        if (!tableam_index_scanpos_advance(scan,ForwardScanDirection,&batch,pos))
        {
            batch=tableam_index_fetch_next_batch(scan,ForwardScanDirection,batch,pos);
            if (!batch) break;
            tableam_index_scanpos_nextbatch(scan,ForwardScanDirection,batch);
        }
        seen++;
    }
    index_endscan(scan);
    index_close(rel,AccessShareLock);
    return seen;
}
static void
verify_choice(ChoiceState *c, EState *estate, CustomScan *plan, List *data, ParamListInfo p, int flags)
{
    int mode=intVal(lfourth(data));
    List *sizes=lthird(data);
    int D=intVal(list_nth(sizes,4));
    int first=c->chosen;
    int other=3-first;
    int64 start;
    c->before=first;
    c->first_seen=c->second_seen=-1;
    if (mode<28 || (first!=1 && first!=2) || Max(c->x,c->y)>32 ||
        p->params[0].isnull || p->params[1].isnull ||
        (flags&EXEC_FLAG_EXPLAIN_ONLY) || IsolationIsSerializable() ||
        !IsMVCCSnapshot(estate->es_snapshot))
        return;
    c->cap=mode==28 ? 17 : Min(4097,17+8*(Min(D,511)-1));
    start=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit;
    c->first_seen=prefix_tids(plan,estate,p,first,c->cap);
    if (c->first_seen==c->cap)
    {
        c->second_seen=prefix_tids(plan,estate,p,other,17);
        if (c->second_seen<17) c->chosen=other;
    }
    c->probe_blocks=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit-start;
}
'''
def source():
    code=prev.source().replace('mode==25 || mode==26','mode==25 || mode==26 || mode>=28')
    code=code.replace('if (mode==26)','if (mode==26 || mode>=28)')
    code=code.replace('    int x,y,chosen,','    int before,first_seen,second_seen,cap;\n    int64 probe_blocks;\n    int x,y,chosen,')
    code=code.replace('static Node *\nnew_choice',GUARD+'\nstatic Node *\nnew_choice')
    code=code.replace('    c->child=ExecInitNode(','''    verify_choice(c,estate,plan,data,p,eflags);
    c->child=ExecInitNode(''')
    code=code.replace('    ExplainPropertyInteger("Menu",',r'''    ExplainPropertyInteger("Before",NULL,c->before,es);
    ExplainPropertyInteger("First TIDs",NULL,c->first_seen,es);
    ExplainPropertyInteger("Second TIDs",NULL,c->second_seen,es);
    ExplainPropertyInteger("Cap",NULL,c->cap,es);
    ExplainPropertyInteger("Probe blocks",NULL,c->probe_blocks,es);
    ExplainPropertyInteger("Menu",''')
    assert all(v in code for v in ['verify_choice(c,','if (mode==26 || mode>=28)','0,0,27,PGC_SUSET','int before,'])
    return code.replace('0,0,27,PGC_SUSET','0,0,29,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
