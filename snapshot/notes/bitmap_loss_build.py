"""Replay a single bitmap from given ordered TIDs. Never intersect it in C."""
from pathlib import Path
import subprocess as sp,hashlib
source=r'''
#include "postgres.h"
#include "fmgr.h"
#include "miscadmin.h"
#include "access/htup_details.h"
#include "catalog/pg_type_d.h"
#include "nodes/tidbitmap.h"
#include "utils/array.h"
#include "utils/builtins.h"
#include "utils/lsyscache.h"

PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(bt_repack);

Datum
bt_repack(PG_FUNCTION_ARGS)
{
    ArrayType *arr = PG_GETARG_ARRAYTYPE_P(0);
    int m=PG_GETARG_INT32(1);
    Datum *items;
    bool *nulls;
    int n,e=0,l=0;
    int16 len;
    bool byval;
    char align;
    StringInfoData out;
    TIDBitmap *map;
    TBMPrivateIterator *it;
    TBMIterateResult p;
    if (!superuser() || m<64 || m>16384 || ARR_ELEMTYPE(arr)!=TIDOID)
        elog(ERROR,"lab only");
    get_typlenbyvalalign(TIDOID,&len,&byval,&align);
    deconstruct_array(arr,TIDOID,len,byval,align,&items,&nulls,&n);
    if (n>100000)
        elog(ERROR,"lab size exceeded");
    map=tbm_create((Size)m*1024,NULL);
    for (int i=0;i<n;i++)
    {
        ItemPointer tid;
        if (nulls[i])
            elog(ERROR,"null witness");
        tid=(ItemPointer)DatumGetPointer(items[i]);
        if (!ItemPointerIsValid(tid) || ItemPointerGetOffsetNumber(tid)>MaxHeapTuplesPerPage)
            elog(ERROR,"invalid witness");
        tbm_add_tuples(map,tid,1,false);
    }
    initStringInfo(&out);
    appendStringInfo(&out,"{\"capacity\":%d,\"pages\":[",tbm_calculate_entries((Size)m*1024));
    it=tbm_begin_private_iterate(map);
    while(tbm_private_iterate(it,&p))
    {
        if(p.lossy)
            appendStringInfo(&out,"%s%u",l++?",":"",p.blockno);
        else e++;
    }
    tbm_end_private_iterate(it);
    tbm_free(map);
    appendStringInfo(&out,"],\"exact\":%d}",e);
    PG_RETURN_TEXT_P(cstring_to_text(out.data));
}
'''
def build(block):
    h=Path.home()/f'b{block}'/'inst'
    out=h/'lib/postgresql/bt_repack.so'
    sp.run(['cc','-shared','-fPIC','-O2','-Wall','-Werror=implicit-function-declaration','-I'+str(h/'include/postgresql/server'),'-o',out,'-xc','-'],input=source,text=True,check=True)
    print(block,hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':
    for b in (8,32):build(b)
