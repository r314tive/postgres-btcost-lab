"""Three alternative MCV profiles for a cached LabChoice. SQL semantics stay in the child."""
import hashlib
if __package__:
    from . import reuse_adapt as prev
else:import reuse_adapt as prev
PROFILE=r'''
#include "common/hashfn.h"
/* Bytewise comparison is valid only for the deterministic C locale in this lab. */
static int cmp_key(Oid type, Datum a, Datum b)
{
    if (type==INT8OID)
        return (DatumGetInt64(a)>DatumGetInt64(b))-(DatumGetInt64(a)<DatumGetInt64(b));
    else
    {
        text *x=DatumGetTextPP(a), *y=DatumGetTextPP(b);
        int nx=VARSIZE_ANY_EXHDR(x), ny=VARSIZE_ANY_EXHDR(y);
        int v=memcmp(VARDATA_ANY(x),VARDATA_ANY(y),Min(nx,ny));
        return v ? v : nx-ny;
    }
}
static Const *keep_key(Oid type, Datum a)
{
    Datum value=type==TEXTOID?PointerGetDatum(DatumGetTextPCopy(a)):a;
    return makeConst(type,-1,type==TEXTOID?DEFAULT_COLLATION_OID:InvalidOid,
                     type==TEXTOID?-1:8,value,false,type==INT8OID);
}
static uint64 compact_key(Oid type, Datum a)
{
    text *key;
    if (type==INT8OID) return (uint64)DatumGetInt64(a);
    key=DatumGetTextPP(a);
    return hash_bytes_extended((unsigned char *)VARDATA_ANY(key),VARSIZE_ANY_EXHDR(key),0);
}
typedef struct LabEntry { uint64 key; int rows; } LabEntry;
static int cmp_entry(const void *x, const void *y)
{
    const LabEntry *a=x,*b=y;
    return (a->key>b->key)-(a->key<b->key);
}
static int residual(int n,double sum,double ndv,int cnt)
{
    return (int)clamp_row_est(n*Max(0.,1.-sum)/Max(1.,ndv-cnt));
}
static List *
profile(PlannerInfo *root, Index rti, int col, Oid type, int n, int mode)
{
    VariableStatData data={0};
    bool def;
    AttStatsSlot ss;
    double ndv, sum=0;
    List *values=NIL;
    int cnt=0;
    examine_variable(root,(Node*)makeVar(rti,col,type,-1,type==TEXTOID?DEFAULT_COLLATION_OID:InvalidOid,0),rti,&data);
    ndv=Max(1,rint(get_variable_numdistinct(&data,&def)));
    if (!data.acl_ok || !HeapTupleIsValid(data.statsTuple)) elog(ERROR,"statistics not accessible");
    if (get_attstatsslot(&ss,data.statsTuple,STATISTIC_KIND_MCV,InvalidOid,
                          ATTSTATSSLOT_VALUES|ATTSTATSSLOT_NUMBERS))
    {
        int m=ss.nvalues;
        if (ss.valuetype!=type || m!=ss.nnumbers) elog(ERROR,"bad lab stats");
        cnt=mode==25 || mode==26 ? m : Min(32,m);
        if (mode==26)
        {
            LabEntry *entries=palloc_array(LabEntry,m);
            bytea *out=palloc(VARHDRSZ+12*m);
            char *ptr=VARDATA(out);
            SET_VARSIZE(out,VARHDRSZ+12*m);
            for (int j=0;j<m;j++)
            {
                sum+=ss.numbers[j];
                entries[j].key=compact_key(type,ss.values[j]);
                entries[j].rows=(int)clamp_row_est(ss.numbers[j]*(double)n);
            }
            qsort(entries,m,sizeof(LabEntry),cmp_entry);
            for (int j=0;j<m;j++)
            {
                memcpy(ptr+12*j,&entries[j].key,8);
                memcpy(ptr+12*j+8,&entries[j].rows,4);
            }
            pfree(entries);
            values=list_make1(makeConst(BYTEAOID,-1,InvalidOid,-1,PointerGetDatum(out),false,false));
        }
        else
        {
            for (int j=0;j<cnt;j++)
            {
                sum+=ss.numbers[j];
                values=lappend(values,list_make2(keep_key(type,ss.values[j]),
                    makeInteger((int)clamp_row_est(ss.numbers[j]*(double)n))));
            }
            if (mode==27 && m>cnt)
            {
                double all=sum;
                Datum lo=ss.values[cnt],hi=lo;
                for (int j=cnt;j<m;j++)
                {
                    if (cmp_key(type,ss.values[j],lo)<0) lo=ss.values[j];
                    if (cmp_key(type,ss.values[j],hi)>0) hi=ss.values[j];
                    all+=ss.numbers[j];
                }
                values=lappend(values,list_make3(keep_key(type,lo),keep_key(type,hi),
                                                makeInteger(residual(n,all,ndv,m))));
            }
        }
        free_attstatsslot(&ss);
    }
    ReleaseVariableStats(data);
    return lcons(makeInteger(residual(n,sum,ndv,cnt)),values);
}
static int
frequency(List *stats, ParamExternData *d)
{
    ListCell *lc;
    int other=intVal(linitial(stats));
    if (d->isnull) return 1;
    if (list_length(stats)==2 && IsA(lsecond(stats),Const))
    {
        Const *v=lsecond_node(Const,stats);
        bytea *b=DatumGetByteaPP(v->constvalue);
        const char *ptr=VARDATA_ANY(b);
        int lo=0,hi=VARSIZE_ANY_EXHDR(b)/12;
        uint64 key=compact_key(d->ptype,d->value);
        while (lo<hi)
        {
            int mid=lo+(hi-lo)/2;
            uint64 value;
            memcpy(&value,ptr+12*mid,8);
            if (key==value)
            {
                int count;
                memcpy(&count,ptr+12*mid+8,4);
                return count;
            }
            if (key<value) hi=mid; else lo=mid+1;
        }
        return other;
    }
    for_each_from(lc,stats,1)
    {
        List *pair=lfirst(lc);
        Const *v=linitial_node(Const,pair);
        if (list_length(pair)==3)
        {
            Const *upper=lsecond_node(Const,pair);
            if (cmp_key(d->ptype,d->value,v->constvalue)<0 ||
                cmp_key(d->ptype,d->value,upper->constvalue)>0)
                return intVal(lthird(pair));
            return other;
        }
        if (v->consttype==TEXTOID)
        {
            if (DatumGetBool(DirectFunctionCall2Coll(texteq,DEFAULT_COLLATION_OID,d->value,v->constvalue)))
                return intVal(lsecond(pair));
        }
        else if (DatumGetInt64(d->value)==DatumGetInt64(v->constvalue))
            return intVal(lsecond(pair));
    }
    return other;
}
'''
def source():
    code=prev.source()
    code=code[:code.index('static List *\nprofile(')]+PROFILE+code[code.index('static int\nwinner('):]
    for s in ('3,TEXTOID','1,INT8OID'):
        tag='profile(root,rti,'+s+',n'
        assert code.count(tag+')')==1
        code=code.replace(tag+')',tag+',mode)')
    assert code.count('0,0,24,PGC_SUSET')==1
    return code.replace('0,0,24,PGC_SUSET','0,0,27,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
