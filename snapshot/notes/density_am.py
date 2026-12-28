"""Two alternative implementations of the linear-leaf part of a forward skip scan."""
import hashlib,difflib
if __package__:from . import density_meter as m
else:import density_meter as m
NAMES=['btleafline','btleafhint']
MATCH=r'''
        /*
         * Only for a forward, nonparallel skip with a non-range first
         * key already passed on this ordinary leaf, followed by scalar
         * int8 equality. Never applies to the high key, adjacent page
         * rechecks, row quals, NULL searches or search arrays on id.
         */
        if (pstate.forcenonrequired && pstate.startikey == 1 &&
            so->skipScan && scan->parallel_scan == NULL &&
            so->numberOfKeys == 2 && so->numArrayKeys == 1 &&
            (so->keyData[0].sk_flags & SK_BT_SKIP) &&
            so->arrayKeys[0].null_elem && so->keyData[1].sk_attno == 2 &&
            so->keyData[1].sk_strategy == BTEqualStrategyNumber &&
            (so->keyData[1].sk_flags & ~(SK_BT_REQFWD | SK_BT_REQBKWD |
                                        SK_BT_DESC | SK_BT_NULLS_FIRST)) == 0 &&
            so->keyData[1].sk_func.fn_oid == F_INT8EQ &&
            indnatts == 2 && TupleDescAttr(rel->rd_att, 1)->atttypid == INT8OID)
        {
            lab_filter = true;
            lab_key = DatumGetInt64(so->keyData[1].sk_argument);
        }
'''
CHECK=r'''
            /*
             * A miss cannot advance a scalar key in forced non-required
             * mode. Keep matches, NULLs, posting lists and other cases on
             * the original path including every visibility operation.
             */
            if (lab_filter && !IndexTupleHasNulls(itup) &&
                !BTreeTupleIsPosting(itup))
            {
                bool nil;
                Datum val = index_getattr(itup, 2, rel->rd_att, &nil);

                if (!nil && DatumGetInt64(val) != lab_key)
                {
                    offnum = OffsetNumberNext(offnum);
                    continue;
                }
            }
'''
HINT=r'''
    /*
     * Do not activate the optional startikey optimization on a sibling
     * dominated by one leading value. Keep the existing array machinery
     * and look-ahead. Limit to a single non-range skip, no real SAOP.
     */
    if (so->skipScan && scan->parallel_scan == NULL &&
        ScanDirectionIsForward(pstate->dir) &&
        so->numArrayKeys == 1 && so->numberOfKeys == 2 &&
        so->arrayKeys[0].null_elem &&
        (so->keyData[0].sk_flags & SK_BT_SKIP) &&
        so->keyData[0].sk_attno == 1 &&
        so->keyData[1].sk_attno == 2 &&
        so->keyData[1].sk_func.fn_oid == F_INT8EQ &&
        (so->keyData[1].sk_flags & ~(SK_BT_REQFWD | SK_BT_REQBKWD |
                                    SK_BT_DESC | SK_BT_NULLS_FIRST)) == 0 &&
        IndexRelationGetNumberOfKeyAttributes(rel) == 2 &&
        TupleDescAttr(rel->rd_att, 0)->atttypid == INT4OID &&
        TupleDescAttr(rel->rd_att, 1)->atttypid == INT8OID &&
        pstate->finaltup && pstate->maxoff - pstate->minoff >= 32)
    {
        OffsetNumber mid = (pstate->minoff + pstate->maxoff) / 2;
        ItemId line = PageGetItemId(pstate->page, mid);
        IndexTuple sample = (IndexTuple) PageGetItem(pstate->page, line);

        if (_bt_keep_natts_fast(rel, firsttup, sample) > 1)
            return;
    }
'''
def patch(raw,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()==m.HASH['nbtreadpage.c']
    code=raw.decode()
    def tabs(txt):return txt.replace('    ','\t')
    def insert(text,needle,new,before=False):
        assert text.count(needle)==1
        return text.replace(needle,tabs(new)+needle if before else needle+tabs(new))
    x=insert(code,'#include "utils/rel.h"\n','#include "utils/fmgroids.h"\n')
    if v=='btleafhint':
        x=insert(x,'\tfirsttup = (IndexTuple) PageGetItem(pstate->page, iid);\n',HINT)
    else:
        x=insert(x,'\tBTReadPageState pstate;\n','    bool        lab_filter = false;\n    int64       lab_key = 0;\n')
        x=insert(x,'\t\t/* load items[] in ascending order */\n',MATCH+'\n',True)
        needle='\t\t\tpstate.offnum = offnum;\n'
        pos=x.index(needle,x.index('/* load items[] in ascending order */'))
        x=x[:pos]+tabs(CHECK)+'\n'+x[pos:]
    path='src/backend/access/nbtree/nbtreadpage.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),x.splitlines(True),'a/'+path,'b/'+path)).encode()
