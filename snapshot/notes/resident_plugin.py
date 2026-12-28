"""Specialized lab-only hook. Look up addresses at resident B-tree edges."""
from pathlib import Path
import hashlib
if __package__:
    from . import cache_plugin as core
else:import cache_plugin as core
ROLES={'subset':16,'guard':17,'edges':18,'both':19}
HEAD=r'''
#include "access/nbtree.h"
#include "access/xact.h"
#include "catalog/pg_statistic.h"
#include "utils/fmgroids.h"

static int native_id, proposed, reason;

static int
lab_native(RelOptInfo *rel, IndexOptInfo **ix)
{
    Path *best=NULL;
    ListCell *lc;
    foreach(lc,rel->pathlist)
    {
        Path *p=lfirst(lc);
        if (!p->param_info && (!best || compare_path_costs(p,best,TOTAL_COST)<0))
            best=p;
    }
    if (!best) return 0;
    if (best->pathtype==T_SeqScan) return 7;
    if (IsA(best,IndexPath)) return ((IndexPath *) best)->indexinfo==ix[0] ? 1 : 2;
    if (IsA(best,BitmapHeapPath))
    {
        Path *q=((BitmapHeapPath *)best)->bitmapqual;
        if (IsA(q,IndexPath)) return ((IndexPath *)q)->indexinfo==ix[0] ? 3 : 4;
        if (IsA(q,BitmapAndPath))
        {
            Path *first=linitial(((BitmapAndPath *)q)->bitmapquals);
            if (IsA(first,IndexPath)) return ((IndexPath *)first)->indexinfo==ix[0] ? 5 : 6;
        }
    }
    return 0;
}

static OffsetNumber
edge_bound(Relation idx, BTScanInsert key, Buffer buf)
{
    Page p=BufferGetPage(buf);
    BTPageOpaque op=BTPageGetOpaque(p);
    OffsetNumber lo=P_FIRSTDATAKEY(op), hi=PageGetMaxOffsetNumber(p)+1;
    while (lo<hi)
    {
        OffsetNumber mid=lo+(hi-lo)/2;
        if (_bt_compare(idx,key,p,mid) >= (key->nextkey ? 0 : 1))
            lo=mid+1;
        else
            hi=mid;
    }
    return P_ISLEAF(op) ? lo : OffsetNumberPrev(lo);
}

/* ReadRecentBuffer revalidates the tag on pin. Never initiate index I/O here.
 * BUFFER_LOCK_SHARE can wait. A pin changes the usage count in shared buffers. */
static Buffer
edge_pin(Relation rd, BlockNumber blk, Sample *s)
{
    BufferTag tag;
    uint32 hash;
    LWLock *lock;
    int id, j=s->n++;
    s->pos[j]=blk;
    s->status[j]=-1;
    InitBufferTag(&tag,&rd->rd_locator,MAIN_FORKNUM,blk);
    hash=BufTableHashCode(&tag);
    lock=BufMappingPartitionLock(hash);
    if (!LWLockConditionalAcquire(lock,LW_SHARED)) return InvalidBuffer;
    id=BufTableLookup(&tag,hash);
    LWLockRelease(lock);
    if (id<0) { s->status[j]=0; return InvalidBuffer; }
    if (!ReadRecentBuffer(rd->rd_locator,MAIN_FORKNUM,blk,id+1))
        return InvalidBuffer;
    s->status[j]=1;
    LockBuffer(id+1,BUFFER_LOCK_SHARE);
    return id+1;
}
'''
TAIL=r'''
static bool
lab_prefix(PlannerInfo *root, IndexOptInfo *idx, Datum *arg)
{
    VariableStatData data={0};
    TargetEntry *te=linitial_node(TargetEntry,idx->indextlist);
    bool ok=false;
    if (!IsA(te->expr,Var) || get_relation_stats_hook) return false;
    examine_variable(root,(Node *)te->expr,idx->rel->relid,&data);
    if (data.acl_ok && HeapTupleIsValid(data.statsTuple))
    {
        AttStatsSlot slot;
        if (get_attstatsslot(&slot,data.statsTuple,STATISTIC_KIND_MCV,InvalidOid,ATTSTATSSLOT_VALUES) ||
            get_attstatsslot(&slot,data.statsTuple,STATISTIC_KIND_HISTOGRAM,InvalidOid,ATTSTATSSLOT_VALUES))
        {
            if (slot.valuetype==INT4OID && slot.nvalues>0)
            {
                *arg=Int32GetDatum(DatumGetInt32(slot.values[0]));
                ok=true;
            }
            free_attstatsslot(&slot);
        }
    }
    ReleaseVariableStats(data);
    return ok;
}

static bool
lab_target(PlannerInfo *root, RangeTblEntry *rte, IndexPath *path, int slot, bool combine)
{
    IndexOptInfo *idx=path->indexinfo;
    IndexClause *ic=linitial_node(IndexClause,path->indexclauses);
    Node *rhs=lsecond(((OpExpr *)ic->rinfo->clause)->args);
    Datum args[2];
    Relation rd,heap;
    bool ok=true;
    int budget=8, used=0, cap=combine ? 4 : 8;
    ItemPointerData *out;
    BlockNumber pos[8];
    Sample *s=&recent[0];
    if (IsolationIsSerializable() || !IsA(rhs,Const) || ((Const *)rhs)->constisnull ||
        ((Const *)rhs)->consttype!=(slot==1 ? TEXTOID : INT8OID))
        return false;
    if (slot==2 && !lab_prefix(root,idx,args)) return false;
    args[slot-1]=((Const *)rhs)->constvalue;
    rd=relation_open(idx->indexoid,NoLock);
    if (RelationUsesLocalBuffers(rd))
    {
        relation_close(rd,NoLock);
        return false;
    }
    out=palloc(sizeof(ItemPointerData)*MaxTIDsPerBTreePage);
    for (int j=0;j<2;j++)
    {
        bool done;
        int n=edge_read(rd,args,slot,j!=0,out,&done,&budget,&recent[slot]);
        if (n<0) { ok=false;break; }
        if (!n) continue;
        for (int l=0;l<cap/2;l++)
        {
            BlockNumber b=ItemPointerGetBlockNumber(&out[l*(n-1)/(cap/2-1)]);
            bool known=false;
            for (int r=0;r<used;r++) if (pos[r]==b) known=true;
            if (!known) pos[used++]=b;
        }
        if (done) break;
    }
    pfree(out);
    relation_close(rd,NoLock);
    if (!ok || !used) return false;
    if (combine && !sample_hot(rte->relid,idx->rel->pages,4,0,false))
        return false;
    heap=relation_open(rte->relid,NoLock);
    for (int j=0;j<used;j++)
    {
        int i=s->n++;
        s->pos[i]=pos[j];
        s->status[i]=present(heap,pos[j]);
        if (s->status[i]!=1) ok=false;
    }
    relation_close(heap,NoLock);
    return ok;
}
'''
POLICY=r'''
    if (pick>=16)
    {
        bool pass=false;
        mode_seen=pick;
        used_new=false;
        memset(recent,0,sizeof(recent));
        native_id=lab_native(rel,ix);
        proposed=order;
        reason=0;
        if (!native_id || native_id==order ||
            (native_id>=5 && native_id<=6 && order>=5 && order<=6))
            return;
        if (native_id==7 || (native_id==3 && order==1) || (native_id==4 && order==2))
        {
            reason=1;
            pass=true;
        }
        else if (pick==17)
        {
            reason=2;
            pass=sample_hot(rte->relid,rel->pages,16,0,false);
        }
        else if (pick>=18 && order<=4)
        {
            int j=(order-1)%2;
            reason=3;
            pass=lab_target(root,rte,arms[j],j+1,pick==19);
        }
        if (!pass)
            return;
    }
'''
def edge():
    patch=Path(__file__).resolve().parents[1]/'bmsteps.patch'
    added='\n'.join(l[1:]for l in patch.read_text(encoding='utf-8').splitlines() if l.startswith('+'))
    start=added.index('\nint\nlab_bt_edge(')
    stop=added.index('\n}',added.index('\nreject:',start))+2
    seg=added[start:stop]
    seg='static int\nedge_read(Relation rel, Datum *args, int nkeys, bool right, ItemPointer dest, bool *done, int *budget, Sample *track)\n'+seg[seg.index('{\n'):]
    seg=seg.replace('buf = _bt_getbuf(rel, blk, BT_READ);','buf = edge_pin(rel,blk,track);\n\t\tif (!BufferIsValid(buf)) return -1;')
    seg=seg.replace('_bt_binsrch(','edge_bound(').replace('_bt_relbuf(rel, buf);','UnlockReleaseBuffer(buf);')
    seg='\n'.join(l for l in seg.split('\n') if 'visit' not in l)
    assert 'edge_pin' in seg and 'UnlockReleaseBuffer' in seg and 'state' not in seg
    return seg
def source():
    code=core.source().replace('PG_MODULE_MAGIC;',HEAD+edge()+TAIL+'\nPG_MODULE_MAGIC;')
    code=code.replace('static int native_id, proposed, reason;','')
    code=code.replace('static int mode_seen;','static int mode_seen, native_id, proposed, reason;')
    code=code.replace('    if (pick>=11)\n    {','    if (pick>=11 && pick<=15)\n    {')
    code=code.replace('    if (pick==13)\n    {',POLICY+'\n    if (pick==13)\n    {')
    code=code.replace('    appendStringInfo(&out,','    appendStringInfo(&out,',1).replace(r'{\"mode\":%d,',r'{\"origin\":%d,\"proposal\":%d,\"reason\":%d,\"mode\":%d,').replace(',mode_seen,used_new?',',native_id,proposed,reason,mode_seen,used_new?')
    assert 'pass=lab_target' in code and 'pick<=15' in code
    return code.replace('0,0,15,PGC_SUSET','0,0,19,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
