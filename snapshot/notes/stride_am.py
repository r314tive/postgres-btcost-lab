"""Blockwise scalar reject on an already forced, forward, nonrequired leaf.
All matches, killed checks, posting lists and nulls continue via core logic.
"""
import difflib,hashlib
if __package__:from . import phase_jump as j
else:import phase_jump as j
METHOD=r'''
        /*
         * Only for plain non-NULL int4, int8 tuples with two attributes.
         * The second value is at a fixed aligned offset. Copy to avoid
         * strict aliasing and any assumption on Datum width.
         */
        if (lab_filter)
        {
            const Size  base = MAXALIGN(sizeof(IndexTupleData));
            const Size  where = base + DOUBLEALIGN(sizeof(int32));

            while (offnum <= maxoff)
            {
                ItemId      firstid = PageGetItemId(page, offnum);
                IndexTuple  first = (IndexTuple) PageGetItem(page, firstid);
                OffsetNumber limit = Min(offnum + 15, maxoff);
                OffsetNumber safe = offnum;
                int64       val;

                if (!ItemIdIsNormal(firstid) || IndexTupleHasNulls(first) ||
                    BTreeTupleIsPosting(first))
                    break;
                memcpy(&val, (char *) first + where, sizeof(val));
                if (val == lab_key)
                    break;
                if (limit == offnum + 15)
                {
                    int32       key;
                    int         span = 16;

                    memcpy(&key, (char *) first + base, sizeof(key));
                    for (;;)
                    {
                        OffsetNumber probe = Min(offnum + span - 1, maxoff);
                        ItemId      testid = PageGetItemId(page, probe);
                        IndexTuple  end = (IndexTuple) PageGetItem(page, testid);
                        int32       other;
                        int64       value;

                        if (!ItemIdIsNormal(testid) || IndexTupleHasNulls(end) ||
                            BTreeTupleIsPosting(end))
                            break;
                        memcpy(&other, (char *) end + base, sizeof(other));
                        if (other != key)
                            break;
                        memcpy(&value, (char *) end + where, sizeof(value));
                        if (value == lab_key || ((value < lab_key) != (val < lab_key)))
                            break;
                        safe = probe;
                        if (safe == maxoff)
                            break;
                        span *= 2;
                    }
                }
                /* Equal tenant and both endpoints strictly on one side,
                 * or just one proven miss. No matching tuples in [off,safe]. */
                offnum = OffsetNumberNext(safe);
                for (; offnum <= limit; offnum++)
                {
                    ItemId      lineid = PageGetItemId(page, offnum);
                    IndexTuple  candidate = (IndexTuple) PageGetItem(page, lineid);

                    if (!ItemIdIsNormal(lineid) || IndexTupleHasNulls(candidate) ||
                        BTreeTupleIsPosting(candidate))
                        break;
                    memcpy(&val, (char *) candidate + where, sizeof(val));
                    if (val == lab_key)
                        break;
                }
                pstate.offnum = offnum - 1;
                if (offnum <= limit)
                    break;
            }
            if (offnum > maxoff)
                break;
        }
'''
def patch(raw):
    assert hashlib.sha256(raw).hexdigest()==j.a.m.HASH['nbtreadpage.c']
    src=raw.decode()
    code=src.replace('#include "utils/rel.h"\n','#include "utils/rel.h"\n#include "utils/fmgroids.h"\n#include "utils/fmgrprotos.h"\n#include "catalog/pg_opfamily_d.h"\n',1)
    code=code.replace('\tBTReadPageState pstate;\n','\tBTReadPageState pstate;\n\tbool\t\tlab_filter = false;\n\tint64\t\tlab_key = 0;\n',1)
    marker='\t\t/* load items[] in ascending order */\n'
    assert code.count(marker)==1
    code=code.replace(marker,j.MATCH.replace('    ','\t')+'\n'+marker)
    pos=code.index('\t\t\tItemId\t\tiid = PageGetItemId(page, offnum);',code.index(marker))
    end=code.index('\t\t\t/*',pos)
    before=code[pos:end]
    assert before.count('PageGetItemId')==1
    code=code[:pos]+before.replace('iid = PageGetItemId(page, offnum);','iid;')+''.join(('\t'+line.replace('    ','\t')if line else '')+'\n'for line in METHOD.strip('\n').splitlines())+'\t\t\tiid = PageGetItemId(page, offnum);\n\n'+code[end:]
    path='src/backend/access/nbtree/nbtreadpage.c'
    return ''.join(difflib.unified_diff(src.splitlines(True),code.splitlines(True),'a/'+path,'b/'+path)).encode()
