"""Observe real AM work and compare a restart boundary with an exact ReadBuffer quota."""
import hashlib
if __package__:from . import tail_physical as p
else:import tail_physical as p
DEFINE=r'''
#include <dlfcn.h>
#include "utils/resowner.h"
#include "utils/memutils.h"
typedef void (*LabBegin)(IndexScanDesc, int *);
static LabBegin quota_api;
'''
GUARD=r'''
/* Only the laboratory's own forward scan arms the quota. No rows from this
 * scope can escape. On interruption the caller always keeps the first path. */
static void
quota_choice(ChoiceState *c, EState *estate, CustomScan *plan, List *data, ParamListInfo p, int flags)
{
    int mode=intVal(lfourth(data));
    MemoryContext oldcontext=CurrentMemoryContext;
    ResourceOwner oldowner=CurrentResourceOwner;
    bool hard=(mode==37 || mode==39 || mode==41 || mode==43);
    int64 start;
    if (mode<35)
    {
        verify_choice(c,estate,plan,data,p,flags);
        return;
    }
    c->before=c->chosen;
    c->first_seen=c->second_seen=-1;
    if (c->chosen!=1 || Max(c->x,c->y)>32 || p->params[0].isnull || p->params[1].isnull ||
        (flags&EXEC_FLAG_EXPLAIN_ONLY) || IsolationIsSerializable() ||
        !IsMVCCSnapshot(estate->es_snapshot))
        return;
    if (!quota_api)
        quota_api=(LabBegin)dlsym(RTLD_DEFAULT,"bt_lab_setquota");
    if (!quota_api) elog(ERROR,"requires btquota");
    c->q[0]=mode==35 ? 0 : mode<=37 ? 16 : mode<=39 ? 64 : mode<=41 ? 192 : 1;
    c->q[2]=hard;
    c->q[10]=c->q[11]=-1;
    start=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit;
    (void)ExecGetRangeTableRelation(estate,linitial_node(IndexScan,plan->custom_plans)->scan.scanrelid,false);
    if (hard)
        BeginInternalSubTransaction(NULL);
    PG_TRY();
    {
        verify_choice(c,estate,plan,data,p,flags);
        quota_api(NULL,NULL);
        if (hard)
        {
            ReleaseCurrentSubTransaction();
            MemoryContextSwitchTo(oldcontext);
            CurrentResourceOwner=oldowner;
        }
    }
    PG_CATCH();
    {
        ErrorData *error;
        quota_api(NULL,NULL);
        if (!hard) PG_RE_THROW();
        MemoryContextSwitchTo(oldcontext);
        error=CopyErrorData();
        FlushErrorState();
        RollbackAndReleaseCurrentSubTransaction();
        MemoryContextSwitchTo(oldcontext);
        CurrentResourceOwner=oldowner;
        if (!c->q[3] || error->sqlerrcode!=MAKE_SQLSTATE('P','Z','7','2','1'))
            ReThrowError(error);
        FreeErrorData(error);
    }
    PG_END_TRY();
    if (c->q[3]) c->chosen=c->before;
    c->probe_blocks=pgBufferUsage.shared_blks_read+pgBufferUsage.shared_blks_hit-start;
}
'''
FIELDS=['Quota','Counted','Strict','Stopped','Starts','Siblings','Batches','Items','Meta','Consumed','First cost','Last batch']
def source():
    code=p.source().replace('    int runs,limit,target;','    int runs,limit,target,q[12],part[12];')
    code=code.replace('static int\nprefix_tids',DEFINE+'\nstatic int\nprefix_tids')
    code=code.replace('int arm, int cap, ChoiceState *c)','int arm, int cap, ChoiceState *c, int *q)')
    code=code.replace('    index_rescan(scan,&key,1,NULL,0);','''    if (q) quota_api(scan,q);
    index_rescan(scan,&key,1,NULL,0);''')
    code=code.replace('        seen++;','''        seen++;
        if (q)
        {
            if (seen==1) q[10]=q[1];
            q[9]=seen;
            q[11]=batch->lastItem-batch->firstItem+1;
        }''',1)
    code=code.replace('    index_endscan(scan);','    if (q) quota_api(NULL,NULL);\n    index_endscan(scan);',1)
    code=code.replace('first,c->cap,c);','''first,c->cap,c,mode>=35 ? c->q : NULL);
        memcpy(c->part,c->q,sizeof(c->part));
        if (c->q[3]) return;''')
    code=code.replace('first,c->cap,NULL);','first,c->cap,NULL,NULL);')
    code=code.replace('other,17,NULL);','other,17,NULL,NULL);')
    code=code.replace('mode==34','mode>=34')
    code=code.replace('            c->second_seen=prefix_tids(plan,estate,p,other,c->limit,NULL);','''            c->q[9]=0;
            c->q[10]=c->q[11]=-1;
            c->second_seen=prefix_tids(plan,estate,p,other,c->limit,NULL,mode>=35 ? c->q : NULL);''')
    code=code.replace('    verify_choice(c,estate,plan,data,p,eflags);','    quota_choice(c,estate,plan,data,p,eflags);')
    code=code.replace('static Node *\nnew_choice',GUARD+'\nstatic Node *\nnew_choice')
    tokens=''.join(f'    ExplainPropertyInteger("{name} {field}",NULL,c->{ident}[{j}],es);\n'
            for name,ident in [('All','q'),('A','part')]for j,field in enumerate(FIELDS))
    code=code.replace('    ExplainPropertyInteger("Before",',tokens+'    ExplainPropertyInteger("Before",')
    assert all(v in code for v in ['quota_choice(c,','if (q) quota_api(scan','int *q)','c->part,c->q','0,0,34,PGC_SUSET'])
    return code.replace('0,0,34,PGC_SUSET','0,0,43,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
