"""Skip certified empty stretches on a forced sibling, keeping normal high-key handling."""
import difflib,hashlib
if __package__:from . import density_am as a
else:import density_am as a
MATCH=a.MATCH.replace('indnatts == 2 &&',r'''so->keyData[1].sk_func.fn_addr == int8eq &&
            so->keyData[0].sk_attno == 1 &&
            indnatts == 2 && IndexRelationGetNumberOfKeyAttributes(rel) == 2 &&
            rel->rd_opfamily[0] == INTEGER_BTREE_FAM_OID &&
            rel->rd_opfamily[1] == INTEGER_BTREE_FAM_OID &&
            rel->rd_opcintype[0] == INT4OID && rel->rd_opcintype[1] == INT8OID &&
            TupleDescAttr(rel->rd_att, 0)->atttypid == INT4OID &&
           ''')
CHECK=r'''            /*
             * Forced checks of a scalar equality cannot move the array.
             * With equal leading int4 keys, id between the two endpoints
             * is monotone. If both endpoints lie strictly on the same
             * side of the target the entire interval is a miss. This
             * works in either sort order. Never use a NULL endpoint.
             */
            if (lab_filter && !IndexTupleHasNulls(itup) &&
                !BTreeTupleIsPosting(itup))
            {
                bool        nil;
                int64       val = DatumGetInt64(index_getattr(itup, 2, rel->rd_att, &nil));

                passes_quals = val == lab_key;
                if (!passes_quals && offnum >= lab_next && offnum + 31 <= maxoff)
                {
                    int32       key = DatumGetInt32(index_getattr(itup, 1, rel->rd_att, &nil));
                    OffsetNumber safe = offnum;
                    int         span = 32;

                    /* Back off for short runs, grow exponentially on long ones. */
                    lab_next = offnum + 32;
                    for (;;)
                    {
                        OffsetNumber hi = Min(offnum + span - 1, maxoff);
                        ItemId      endid = PageGetItemId(page, hi);
                        IndexTuple  end = (IndexTuple) PageGetItem(page, endid);
                        int64       other;

                        if (IndexTupleHasNulls(end) || BTreeTupleIsPosting(end) ||
                            DatumGetInt32(index_getattr(end, 1, rel->rd_att, &nil)) != key)
                            break;
                        other = DatumGetInt64(index_getattr(end, 2, rel->rd_att, &nil));
                        if (other == lab_key || ((other < lab_key) != (val < lab_key)))
                            break;
                        safe = hi;
                        if (hi == maxoff)
                            break;
                        span *= 2;
                    }
                    if (safe > offnum)
                    {
                        pstate.offnum = safe;
                        offnum = OffsetNumberNext(safe);
                        continue;
                    }
                }
            }
            else
                passes_quals = _bt_checkkeys(scan, &pstate, arrayKeys,
                                             itup, indnatts);
'''
def patch(raw):
    assert hashlib.sha256(raw).hexdigest()==a.m.HASH['nbtreadpage.c']
    src=raw.decode()
    code=src
    def add(needle,body,before=False):
        nonlocal code
        assert code.count(needle)==1
        block=body.replace('    ','\t')
        code=code.replace(needle,block+needle if before else needle+block)
    add('#include "utils/rel.h"\n','#include "utils/fmgroids.h"\n#include "utils/fmgrprotos.h"\n#include "catalog/pg_opfamily_d.h"\n')
    add('\tBTReadPageState pstate;\n','    bool        lab_filter = false;\n    int64       lab_key = 0;\n    OffsetNumber lab_next = 0;\n')
    add('\t\t/* load items[] in ascending order */\n',MATCH+'\n',True)
    pos=code.index('\t\t\tpasses_quals = _bt_checkkeys(',code.index('/* load items[] in ascending order */'))
    end=code.index('itup, indnatts);\n',pos)+len('itup, indnatts);\n')
    code=code[:pos]+CHECK.replace('    ','\t')+code[end:]
    path='src/backend/access/nbtree/nbtreadpage.c'
    return ''.join(difflib.unified_diff(src.splitlines(True),code.splitlines(True),'a/'+path,'b/'+path)).encode()
