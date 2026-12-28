"""Serial scan verification only. Return every visible TID in order, never an abbreviated digest."""
from pathlib import Path
import pager_build as g
from slice_build import sub
loop=r'''
    {
        int j = side;
        Meter *s = &states[j];
        int64 rows=0, work=0, pauses=0, prim=0, leaf=0;
        initStringInfo(&out);
        appendStringInfoString(&out,"{\"tids\":[");
        for (;;)
        {
            s->start = used_buffers();
            s->stopped = false;
            s->limit = first;
            while (first ? heapam_index_plain_batch_getnext_slot(scans[j],ForwardScanDirection,slots[j])
                         : table_index_getnext_slot(scans[j],ForwardScanDirection,slots[j]))
            {
                bool isnull;
                Datum arg=slot_getattr(slots[j],j ? 3 : 1,&isnull);
                ItemPointer tid=&slots[j]->tts_tid;
                if (scans[j]->xs_recheck || !ItemPointerIsValid(tid))
                    elog(ERROR,"invalid scan state");
                if (!isnull && (j ? DatumGetBool(DirectFunctionCall2Coll(texteq, PG_GET_COLLATION(),arg,param))
                                  : DatumGetInt64(arg)==target))
                    count[j]++;
                appendStringInfo(&out,"%s%ld",rows ? "," : "",
                    (long)ItemPointerGetBlockNumber(tid)*65536+ItemPointerGetOffsetNumber(tid));
                rows++;
                ExecClearTuple(slots[j]);
            }
            work+=used_buffers()-s->start;
            if (!s->stopped)break;
            pauses++;
            prim+=s->pending==1;
            leaf+=s->pending==2;
        }
        appendStringInfo(&out,"],\"answer\":%ld,\"work\":%ld,\"pauses\":%ld,\"prim\":%ld,\"leaf\":%ld}",
                         (long)count[j],(long)work,(long)pauses,(long)prim,(long)leaf);
    }
'''
def tweak(src):
    src=src[:src.index('PG_FUNCTION_INFO_V1(bt_page);')]+'''PG_FUNCTION_INFO_V1(bt_stream);
Datum
bt_stream(PG_FUNCTION_ARGS)
{
'''+src[src.index('    Snapshot snap ='):]
    src=sub(src,'if (first < 1)','if (first < 0 || step > 0)')
    src=src[:src.index('    if (detail)')]+src[src.index('    if (!superuser()'):]
    src=src[:src.index('    for (;;)\n    {\n        int j = side;')]+loop+src[src.index('    for (int j=1; j>=0; j--)'):]
    return src[:src.index('    if (detail)')]+'''    PG_RETURN_TEXT_P(cstring_to_text_with_len(out.data,out.len));
}
'''
def build(block):
    src=Path(g.__file__).read_text()
    src=sub(src,'    exec(src,env)',r'''    env['tweak']=tweak
    src=src.replace('bt_page.so','bt_stream.so')
    src=sub(src,"    tmp['build'](block)","    tmp['after']=tweak(tmp['after'])\n    tmp['build'](block)")
    exec(src,env)''')
    env={'__name__':'lab','tweak':tweak}
    exec(src,env)
    env['build'](block)
if __name__=='__main__':
    for n in (8,32):build(n)
