"""Backend-local bounded memory of the last completed path. Synthetic fixture only."""
from pathlib import Path
import pager_build as g
from slice_build import sub
head=r'''
#include "common/hashfn.h"
typedef struct History
{
    Oid heap;
    uint32 key;
    int64 target;
    int64 work;
    int side;
    TransactionId xmin, xmax;
    CommandId cid;
    bool quiet;
} History;
/* Raw keys and rows are never copied. A collision can only alter scheduling. */
static History recent[32];
static unsigned int cursor = 0;
static int scenario = 0;
static struct {
    int first, chosen, hit, winning, turns;
    int64 work[2], matches;
} last;

PG_FUNCTION_INFO_V1(bt_hint);
PG_FUNCTION_INFO_V1(bt_last_hint);
Datum
bt_last_hint(PG_FUNCTION_ARGS)
{
    char *result;

    if (!superuser())
        elog(ERROR,"lab only");
    result = psprintf("[%d,%d,%d,%d,%d,%ld,%ld,%ld]",last.hit,last.chosen,last.first,
                      last.winning,last.turns,(long)last.work[0],(long)last.work[1],
                      (long)last.matches);
    PG_RETURN_TEXT_P(cstring_to_text(result));
}
Datum
bt_hint(PG_FUNCTION_ARGS)
{
'''
vars=r'''    int mode=PG_GETARG_INT32(6);
    int trial=PG_GETARG_INT32(7);
    int first=1;
    bool init=true;
    History *hint=NULL;
    text *key;
    uint32 sig;
    int64 key_id=mode==1 ? 0 : target;
    bool quiet;

    if (step!=1 || mode<0 || mode>4)
        elog(ERROR,"bad scheduling mode");
'''
lookup=r'''
    memset(&last,0,sizeof(last));
    if (trial!=scenario)
    {
        memset(recent,0,sizeof(recent));
        scenario=trial;
        cursor=0;
    }
    key=DatumGetTextPP(param);
    sig=hash_bytes((unsigned char *)VARDATA_ANY(key),VARSIZE_ANY_EXHDR(key));
    quiet=snap->xcnt==0 && snap->subxcnt==0 && !snap->suboverflowed && !snap->takenDuringRecovery;
    if (mode)
    {
        for (int i=0; i<lengthof(recent); i++)
        {
            History *h=&recent[i];

            if (h->heap!=RelationGetRelid(heap) || h->key!=sig || h->target!=key_id)
                continue;
            hint=h;
            if (mode==4 && !(quiet && h->quiet && h->xmin==snap->xmin &&
                             h->xmax==snap->xmax && h->cid==snap->curcid))
                break;
            first=(int)Min(h->work+1,mode==3 ? 32 : PG_INT32_MAX);
            side=h->side;
            last.hit=1;
            break;
        }
    }
    last.chosen=side;
    last.first=first;
'''
finish=r'''
    last.winning=side;
    last.work[0]=spent[0];
    last.work[1]=spent[1];
    last.matches=answer;
    if (mode)
    {
        if (!hint)
            hint=&recent[cursor++ % lengthof(recent)];
        hint->heap=RelationGetRelid(heap);
        hint->key=sig;
        hint->target=key_id;
        hint->work=spent[side];
        hint->side=side;
        hint->xmin=snap->xmin;
        hint->xmax=snap->xmax;
        hint->cid=snap->curcid;
        hint->quiet=quiet;
    }
'''
def tweak(src):
    src=src[:src.index('PG_FUNCTION_INFO_V1(bt_page);')]+head+src[src.index('    Snapshot snap ='):]
    src=src[:src.index('    int first =')]+vars+src[src.index('    if (!superuser() ||'):]
    src=sub(src,'    for (;;)\n    {\n        int j = side;',lookup+'    for (;;)\n    {\n        int j = side;')
    src=sub(src,'s->detail = detail;','s->detail = false;')
    src=src[:src.index('        if (detail)')]+'''        last.turns++;
'''+src[src.index('        init = false;'):]
    src=sub(src,'    for (int j=1; j>=0; j--)',finish+'    for (int j=1; j>=0; j--)')
    return src[:src.index('    if (detail)')]+'''    PG_RETURN_INT64(answer);
}
'''
def build(block):
    src=Path(g.__file__).read_text()
    src=sub(src,'    exec(src,env)',r'''    env['tweak']=tweak
    src=src.replace('bt_page.so','bt_hint.so')
    src=sub(src,"    tmp['build'](block)","    tmp['after']=tweak(tmp['after'])\n    tmp['build'](block)")
    exec(src,env)''')
    env={'__name__':'lab','tweak':tweak}
    exec(src,env)
    env['build'](block)
if __name__=='__main__':
    for n in (8,32):build(n)
