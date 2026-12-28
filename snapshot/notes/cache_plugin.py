"""Residency-aware C hooks for the lab. Test controls are independent of the planner."""
import hashlib
if __package__:
    from . import clock_plugin as clock
else:
    import clock_plugin as clock
ROLES={'gate':11,'sham':12,'split':13,'soft':14,'four':15}
HEAD=r'''
#include "access/relation.h"
#include "common/pg_prng.h"
#include "commands/dbcommands.h"
#include "storage/buf_internals.h"
#include "storage/bufmgr.h"
#include "utils/builtins.h"
#include "utils/rel.h"

static int sample_seed=17;
static int mode_seen;
static bool used_new;
typedef struct Sample
{
    int n;
    BlockNumber pos[16];
    int status[16];
} Sample;
static Sample recent[3];

/* Exact uniform sample without replacement for an ideal source of random bits. */
static void
locations(Sample *s, BlockNumber n, int budget, uint64 seed)
{
    pg_prng_state gen;
    int count=Min(budget,n);
    s->n=0;
    pg_prng_seed(&gen,seed);
    for (BlockNumber j=n-count;j<n;j++)
    {
        BlockNumber k=(BlockNumber) pg_prng_uint64_range(&gen,0,j);
        for (int i=0;i<s->n;i++)
            if (s->pos[i]==k) { k=j; break; }
        s->pos[s->n++]=k;
    }
}

/* No pin, I/O, blocking wait for a busy mapping partition, or reuse of buffer ID. */
static int
present(Relation rd, BlockNumber blk)
{
    BufferTag tag;
    uint32 hash;
    LWLock *lock;
    int id, result;
    InitBufferTag(&tag,&rd->rd_locator,MAIN_FORKNUM,blk);
    hash=BufTableHashCode(&tag);
    lock=BufMappingPartitionLock(hash);
    if (!LWLockConditionalAcquire(lock,LW_SHARED))
        return -1;
    id=BufTableLookup(&tag,hash);
    result=(id>=0 && (pg_atomic_read_u64(&GetBufferDescriptor(id)->state)&BM_VALID)!=0);
    LWLockRelease(lock);
    return result;
}

static bool
sample_hot(Oid oid, BlockNumber pages, int budget, int slot, bool soft)
{
    Sample *s=&recent[slot];
    Relation rd=relation_open(oid,NoLock);
    int hits=0, unknown=0;
    if (RelationUsesLocalBuffers(rd) || !pages)
    {
        relation_close(rd,NoLock);
        return false;
    }
    locations(s,pages,budget,(uint64) sample_seed+65537*slot);
    for (int i=0;i<s->n;i++)
    {
        int state=present(rd,s->pos[i]);
        s->status[i]=state;
        hits+=state==1;
        unknown+=state<0;
    }
    relation_close(rd,NoLock);
    return !unknown && (soft ? 4*hits>=3*s->n : hits==s->n);
}

/* Observation from the most recent probe, exported AFTER the measured statement. */
PG_FUNCTION_INFO_V1(lab_sample);
Datum
lab_sample(PG_FUNCTION_ARGS)
{
    StringInfoData out;
    if (!superuser())
        elog(ERROR,"lab only");
    initStringInfo(&out);
    appendStringInfo(&out,"{\"mode\":%d,\"transfer\":%s,\"samples\":[",mode_seen,used_new?"true":"false");
    for (int j=0;j<3;j++)
    {
        Sample *s=&recent[j];
        appendStringInfoString(&out,j?",[":"[");
        for (int i=0;i<s->n;i++)
            appendStringInfo(&out,"%s[%u,%d]",i?",":"",s->pos[i],s->status[i]);
        appendStringInfoChar(&out,']');
    }
    appendStringInfoString(&out,"]}");
    PG_RETURN_TEXT_P(cstring_to_text(out.data));
}

/* Lab-only fixture helpers. Never invoked by the optimizer. */
PG_FUNCTION_INFO_V1(lab_mask);
Datum
lab_mask(PG_FUNCTION_ARGS)
{
    Sample s;
    int pages=PG_GETARG_INT32(0);
    int seed=PG_GETARG_INT32(1);
    char *mask;
    if (!superuser() || pages<1 || pages>50000 || seed<1)
        elog(ERROR,"bad fixture");
    mask=palloc(pages+1);
    memset(mask,'0',pages);
    mask[pages]=0;
    locations(&s,pages,16,seed);
    for (int i=0;i<s.n;i++)
        mask[s.pos[i]]='1';
    PG_RETURN_TEXT_P(cstring_to_text(mask));
}
PG_FUNCTION_INFO_V1(lab_set_pages);
Datum
lab_set_pages(PG_FUNCTION_ARGS)
{
    Oid oid=PG_GETARG_OID(0);
    char *mask=text_to_cstring(PG_GETARG_TEXT_PP(1));
    Relation rd;
    int32 evicted=0, flushed=0, skipped=0, count=0;
    BlockNumber n;
    int len=strlen(mask);
    if (!superuser() || strcmp(get_database_name(MyDatabaseId),"trial"))
        elog(ERROR,"private fixture only");
    rd=relation_open(oid,AccessShareLock);
    if (RelationUsesLocalBuffers(rd) || RelationGetNamespace(rd)!=PG_PUBLIC_NAMESPACE ||
        (strcmp(RelationGetRelationName(rd),"t") && strcmp(RelationGetRelationName(rd),"t_a") &&
         strcmp(RelationGetRelationName(rd),"t_by_id")))
        elog(ERROR,"unexpected relation");
    n=RelationGetNumberOfBlocks(rd);
    if (!n || n>50000 || (len!=1 && len!=n) || strspn(mask,"01")!=len)
        elog(ERROR,"bad residency mask");
    EvictRelUnpinnedBuffers(rd,&evicted,&flushed,&skipped);
    if (skipped)
        elog(ERROR,"fixture has %d pinned buffers",skipped);
    for (BlockNumber b=0;b<n;b++)
    {
        CHECK_FOR_INTERRUPTS();
        if (mask[len==1?0:b]=='1')
        {
            Buffer buf=ReadBuffer(rd,b);
            ReleaseBuffer(buf);
            count++;
        }
    }
    for (BlockNumber b=0;b<n;b++)
        if (present(rd,b)!=mask[len==1?0:b]-'0')
            elog(ERROR,"cache preparation failed at %u",b);
    relation_close(rd,AccessShareLock);
    PG_RETURN_INT32(count);
}
'''
def source():
    code=clock.source().replace('PG_MODULE_MAGIC;',HEAD+'\nPG_MODULE_MAGIC;')
    old='    foreach(lc,rel->baserestrictinfo)'
    code=code.replace(old,'''    if (pick>=11)
    {
        bool allow;
        mode_seen=pick;
        used_new=false;
        memset(recent,0,sizeof(recent));
        allow=sample_hot(rte->relid,rel->pages,pick==15 ? 4 : pick==13 ? 12 : 16,0,pick==14);
        if (!allow || pick==12)
            return;
    }
'''+old)
    code=code.replace('order=choose_path(root,rel,rti,arms,pick);','''order=choose_path(root,rel,rti,arms,pick>=11 ? 9 : pick);
    if (pick==13)
    {
        if ((order==1 || order==3 || order==5 || order==6) &&
            !sample_hot(ix[0]->indexoid,ix[0]->pages,2,1,false))
            return;
        if ((order==2 || order==4 || order==5 || order==6) &&
            !sample_hot(ix[1]->indexoid,ix[1]->pages,2,2,false))
            return;
    }
    if (pick>=11)
        used_new=true;''')
    return code.replace('0,0,10,PGC_SUSET','0,0,15,PGC_SUSET').replace('    set_rel_pathlist_hook=only_path;',
        '    DefineCustomIntVariable("lab.seed","Sample seed",NULL,&sample_seed,17,1,1000000000,PGC_SUSET,0,NULL,NULL,NULL);\n    set_rel_pathlist_hook=only_path;')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
