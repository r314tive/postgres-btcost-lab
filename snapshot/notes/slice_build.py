"""Instrument genuine TID boundaries and whole index batch fetches on the pinned backend."""
from pathlib import Path
import meter_build as m
from duel_build import body
def sub(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new)
fields=r'''
    bool detail;
    int64 batchwork;
    int64 batches;
    int64 tids;
'''
fetch=r'''{
        Meter *m = (Meter *)scan->instrument;
        int64 before = m->detail ? used_buffers() : 0;
        scanBatch = tableam_index_fetch_next_batch(scan, direction, scanBatch, scanPos);
        if (m->detail)
        {
            m->batches++;
            m->batchwork += used_buffers()-before;
        }
    }'''
head=r'''PG_FUNCTION_INFO_V1(bt_slice);
PG_FUNCTION_INFO_V1(bt_log);
static Datum slice_work(FunctionCallInfo fcinfo, bool detail);
Datum bt_slice(PG_FUNCTION_ARGS) { return slice_work(fcinfo, false); }
Datum bt_log(PG_FUNCTION_ARGS) { return slice_work(fcinfo, true); }'''
vars=r'''int64 answer;
    int first = PG_GETARG_INT32(6);
    bool init = true;
    StringInfoData out;

    if (first < 1)
        elog(ERROR,"invalid first quota");
    if (detail)
    {
        initStringInfo(&out);
        appendStringInfoString(&out, "{\"turns\":[");
    }'''
prep=r'''Meter *s = &states[j];
        uint64 n = s->inst.nsearches;

        s->detail = detail;
        s->batchwork = s->batches = s->tids = 0;'''
record=r'''if (detail)
        {
            appendStringInfo(&out, "%s[%d,%ld,%ld,%ld,%ld,%ld,%ld,%d,%ld]",
                             init ? "" : ",",j,(long)(step<=0 ? 0 : s->limit),
                             (long)(used_buffers()-s->start),(long)s->batchwork,
                             (long)s->batches,(long)s->tids,(long)(s->inst.nsearches-n),
                             (int)s->stopped,(long)count[j]);
        }
        init = false;
        if (!s->stopped)'''
tail=r'''if (detail)
    {
        appendStringInfo(&out,"],\"answer\":%ld}",(long)answer);
        PG_RETURN_TEXT_P(cstring_to_text_with_len(out.data,out.len));
    }
    PG_RETURN_INT64(answer);'''
def build(block):
    src=Path(m.__file__).read_text()
    tmp={'__name__':'lab'}
    src=sub(src,'bt_meter.so','bt_slice.so')
    src=sub(src,'input=header+before+funcs+after','input=header+before+instrument(funcs)+after')
    def instrument(funcs):
        start=funcs.index('scanBatch = tableam_index_fetch_next_batch(')
        end=funcs.index(';',start)+1
        funcs=sub(funcs,funcs[start:end],fetch)
        loc='/* The scan\'s next TID was set in scan->xs_heaptid for us */'
        return sub(funcs,loc,loc+'\n        if (m->detail) m->tids++;')
    tmp['instrument']=instrument
    exec(src,tmp)
    pre=sub(tmp['before'],'PG_FUNCTION_INFO_V1(bt_meter);','#include "utils/builtins.h"')
    tmp['before']=sub(pre,'bool stopped;','bool stopped;'+fields)
    s=sub(body,'PG_FUNCTION_INFO_V1(bt_duel);',head)
    s=sub(s,'Datum\nbt_duel(PG_FUNCTION_ARGS)','static Datum\nslice_work(FunctionCallInfo fcinfo, bool detail)')
    s=sub(s,'int64 answer;',vars)
    s=sub(s,'Meter *s = &states[j];',prep)
    s=sub(s,'spent[1-j] + step - spent[j]','(init ? first : spent[1-j] + step - spent[j])')
    s=sub(s,'if (!s->stopped)',record)
    tmp['after']=sub(s,'PG_RETURN_INT64(answer);',tail)
    tmp['build'](block)
if __name__=='__main__':
    for b in (8,32):build(b)
