"""Counts for the synchronous execution of one forward t_by_id scan.
No timing from the modified binary is used to evaluate a candidate.
"""
import difflib,hashlib
if __package__:from . import quota_patch as qp,quota_root as rr
else:import quota_patch as qp,quota_root as rr
HASH=dict(qp.HASH,**{'nbtreadpage.c':'9a53b9053cd42efad32c5454a6fcc668db50e8ec2f659a1a991e6d701ecf51d7'})
NAMES=['first','descents','nextpage','compare','binsrch','pages','check','tests','advance','step','jump','look','skip','skipitems','before','keyparts','forced','forced2']
FNS={'nbtsearch.c':['first','search','readnextpage','compare','binsrch'],
     'nbtreadpage.c':['readpage','checkkeys','check_compare','advance_array_keys','array_increment',
                      'binsrch_skiparray_skey','checkkeys_look_ahead']}
def edit(s,name):
    tag='#include "utils/wait_event.h"\n' if name=='nbtree.c'else '#include "utils/rel.h"\n'
    assert s.count(tag)==1
    globalvar='PGDLLEXPORT uint64 bt_lab_meter[20];'if name=='nbtree.c'else 'extern uint64 bt_lab_meter[20];'
    s=s.replace(tag,tag+'\n/* Private, single-query lab instrumentation. */\n'+globalvar+'\n')
    if name=='nbtree.c':
        target='\t/* Each loop iteration performs another primitive index scan */'
        assert s.count(target)>=1
        s=s.replace(target,'\tbt_lab_meter[19] = bt_lab_meter[18] == RelationGetRelid(scan->indexRelation);\n\n'+target,1)
        start=s.index('\nbtgetbatch(')
        pos=s.index('\treturn batch;',start)
        s=s[:pos]+'\tbt_lab_meter[19] = 0;\n'+s[pos:]
        return s
    def mark(f,i):
        nonlocal s
        assert s.count('\n_bt_'+f+'(')==1
        pos=s.index('\n{\n',s.index('\n_bt_'+f+'('))+3
        s=s[:pos]+f'\tuint64\t\tlab_pair pg_attribute_unused() = (bt_lab_meter[{i}] += bt_lab_meter[19]);\n'+s[pos:]
    for i,f in enumerate(FNS[name],0 if name=='nbtsearch.c'else 5):
        mark(f,i)
    if name=='nbtreadpage.c':
        mark('tuple_before_array_skeys',14)
        tag='\t*continuescan = true;\t\t/* default assumption */'
        assert s.count(tag)==1
        s=s.replace(tag,'\tif (forcenonrequired)\n\t{\n\t\tbt_lab_meter[16] += bt_lab_meter[19];\n\t\tif (*ikey == 1)\n\t\t\tbt_lab_meter[17] += bt_lab_meter[19];\n\t}\n'+tag)
        tag='\t\t\tpstate->skip = aheadoffnum + 1;'
        assert s.count(tag)==1
        s=s.replace(tag,'\t\t{\n\t\t\tbt_lab_meter[12] += bt_lab_meter[19];\n\t\t\tbt_lab_meter[13] += bt_lab_meter[19] * (aheadoffnum - pstate->offnum);\n'+tag+'\n\t\t}')
        tag='\t\t\t\t\trequiredOppositeDirOnly = false;'
        assert s.count(tag)==1
        s=s.replace(tag,tag+'\n\n\t\tbt_lab_meter[15] += bt_lab_meter[19];')
    return s
def patch(read):
    out=''
    for name in ('nbtree.c','nbtsearch.c','nbtreadpage.c'):
        raw=read(name)
        assert hashlib.sha256(raw).hexdigest()==HASH[name]
        s=raw.decode()
        path='src/backend/access/nbtree/'+name
        out+=''.join(difflib.unified_diff(s.splitlines(True),edit(s,name).splitlines(True),'a/'+path,'b/'+path))
    return out.encode()

PROBE=rr.PROBE.split('static int\nbt_one_level_runs')[0]+r'''
#include <dlfcn.h>
PG_FUNCTION_INFO_V1(lab_meter);
PG_FUNCTION_INFO_V1(lab_leaves);

Datum
lab_meter(PG_FUNCTION_ARGS)
{
    uint64 *a;
    StringInfoData out;

    if (!superuser())
        elog(ERROR, "isolated experiment only");
    a = (uint64 *)dlsym(RTLD_DEFAULT,"bt_lab_meter");
    if (a == NULL)
        PG_RETURN_TEXT_P(cstring_to_text("[]"));
    initStringInfo(&out);
    appendStringInfoChar(&out,'[');
    for (int i=0;i<18;++i)
        appendStringInfo(&out,"%s" UINT64_FORMAT,i==0?"":",",a[i]);
    appendStringInfoChar(&out,']');
    MemSet(a,0,sizeof(uint64)*20);
    a[18]=PG_GETARG_OID(0);
    PG_RETURN_TEXT_P(cstring_to_text(out.data));
}

/*
 * Diagnostic inventory. Only called in a separate connection before CHECKPOINT.
 * Requires the lab's static unique-pair data with no posting lists or NULLs.
 */
Datum
lab_leaves(PG_FUNCTION_ARGS)
{
    Buffer buf;
    Page page;
    BTPageOpaque op;
    Relation idx;
    BlockNumber child[MaxIndexTuplesPerPage+2];
    int32 pivot[MaxIndexTuplesPerPage+2];
    int64 v[MaxIndexTuplesPerPage+2];
    int num=0;
    StringInfoData out;

    if (!superuser() || IsolationIsSerializable() || RecoveryInProgress())
        elog(ERROR,"isolated experiment only");
    idx=index_open(PG_GETARG_OID(0), AccessShareLock);
    if (idx->rd_rel->relam!=BTREE_AM_OID || IndexRelationGetNumberOfKeyAttributes(idx)!=2 ||
        TupleDescAttr(idx->rd_att,0)->atttypid!=INT4OID ||
        TupleDescAttr(idx->rd_att,1)->atttypid!=INT8OID)
        elog(ERROR,"requires int4,int8");
    buf=_bt_getroot(idx, NULL, BT_READ);
    if (!BufferIsValid(buf))
        elog(ERROR,"empty");
    page=BufferGetPage(buf);
    op=BTPageGetOpaque(page);
    if (!P_ISROOT(op) || op->btpo_level!=1 || !P_RIGHTMOST(op) || P_IGNORE(op))
        elog(ERROR,"requires one internal level");
    for (OffsetNumber j=P_FIRSTDATAKEY(op); j<=PageGetMaxOffsetNumber(page); j++)
    {
        IndexTuple it=(IndexTuple) PageGetItem(page,PageGetItemId(page,j));
        int att=BTreeTupleGetNAtts(it,idx);
        bool nil;
        if (num>=MaxIndexTuplesPerPage+2 || (num>0 && att<1))
            elog(ERROR,"unsupported pivot");
        child[num]=BTreeTupleGetDownLink(it);
        pivot[num]=num?DatumGetInt32(index_getattr(it,1,idx->rd_att,&nil)):0;
        if (num && nil) elog(ERROR,"null prefix");
        v[num]=num && att>1?DatumGetInt64(index_getattr(it,2,idx->rd_att,&nil)):0;
        if (num && att>1 && nil) elog(ERROR,"null id");
        num++;
    }
    _bt_relbuf(idx,buf);
    initStringInfo(&out);
    appendStringInfoChar(&out,'[');
    for (int i=0;i<num;++i)
    {
        int32 prev=0,first=0;
        int runs=0,count=0;
        buf=_bt_getbuf(idx,child[i],BT_READ);
        page=BufferGetPage(buf);
        op=BTPageGetOpaque(page);
        if (!P_ISLEAF(op) || P_IGNORE(op)) elog(ERROR,"unstable fixture");
        for (OffsetNumber j=P_FIRSTDATAKEY(op);j<=PageGetMaxOffsetNumber(page);j++)
        {
            IndexTuple it=(IndexTuple)PageGetItem(page,PageGetItemId(page,j));
            bool nil;
            int32 key=DatumGetInt32(index_getattr(it,1,idx->rd_att,&nil));
            if (nil || BTreeTupleIsPosting(it)) elog(ERROR,"null or posting");
            if (!count) first=key;
            if (!count || prev!=key) runs++;
            count++;
            prev=key;
        }
        _bt_relbuf(idx,buf);
        appendStringInfo(&out,"%s[%d," INT64_FORMAT ",%d,%d,%d,%d]",i?",":"",pivot[i],v[i],first,prev,count,runs);
    }
    index_close(idx,AccessShareLock);
    appendStringInfoChar(&out,']');
    PG_RETURN_TEXT_P(cstring_to_text(out.data));
}
'''
def source():return PROBE
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
