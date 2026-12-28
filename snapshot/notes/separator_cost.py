"""Two nested variants on the unmodified executor. Apply to a clean tree.
Only the second pays for looking at suffix truncation in the root.
"""
import hashlib,math
if __package__:from . import heap_generation as gen
else:import heap_generation as gen
NAMES=['btsepplain','btseproot']
HELP=r'''/*
 * Private prototype for a densely bulk-loaded root with one leaf level.
 * A truncated separator is a sign that rightward checks can continue
 * through the remaining intermediate leaves. Inspect only attribute
 * counts, not data. No pointer outlives the read lock.
 */
static int
bt_lab_cut(Oid oid, int leaves)
{
    Relation    idx = index_open(oid, NoLock);
    Buffer      buf = _bt_getroot(idx, NULL, BT_READ);
    int         answer = 0;

    if (BufferIsValid(buf))
    {
        Page        page = BufferGetPage(buf);
        BTPageOpaque op = BTPageGetOpaque(page);

        if (P_ISROOT(op) && P_LEFTMOST(op) && P_RIGHTMOST(op) &&
            !P_IGNORE(op) && !P_INCOMPLETE_SPLIT(op) && op->btpo_level == 1 &&
            PageGetMaxOffsetNumber(page) == leaves)
        {
            answer = leaves;
            for (OffsetNumber j = P_FIRSTDATAKEY(op) + 1; j <= leaves; j++)
            {
                ItemId      line = PageGetItemId(page, j);
                IndexTuple  it;
                int         attrs;

                if (!ItemIdIsNormal(line))
                {
                    answer = 0;
                    break;
                }
                it = (IndexTuple) PageGetItem(page, line);
                attrs = BTreeTupleGetNAtts(it, idx);
                if (attrs < 1 || attrs > 2 || IndexTupleHasNulls(it) ||
                    BTreeTupleGetHeapTID(it) != NULL)
                {
                    answer = 0;
                    break;
                }
                if (attrs == 1)
                {
                    answer = j - 1;
                    break;
                }
            }
        }
        _bt_relbuf(idx, buf);
    }
    index_close(idx, NoLock);
    return answer;
}

'''
FORM=r'''                        if (n > 1 && index->tree_height == 1 &&
                            (k == pages - 1 || k == pages))
                        {
                            /* Nominal bulkload occupancy for plain int4,int8
                             * entries with default fillfactor, no postings. */
                            int         cap = (BLCKSZ - SizeOfPageHeaderData -
                                                MAXALIGN(sizeof(BTPageOpaqueData)) -
                                                2 * sizeof(ItemIdData) -
                                                BLCKSZ * (100 - BTREE_DEFAULT_FILLFACTOR) / 100) /
                                (MAXALIGN(sizeof(IndexTupleData) + sizeof(int32)) +
                                 sizeof(int64) + sizeof(ItemIdData));
                            double      leaves = pages - 2;

                            if (n > (leaves - 1) * cap + 1 && n <= leaves * cap + 1)
                            {
                                int         cut = CUT;
                                double      descent = cpu_operator_cost *
                                    (ceil(log(n) / log(2.0)) +
                                     (index->tree_height + 1) * DEFAULT_PAGE_CPU_MULTIPLIER);
                                double      linear = Max(0.0, leaves - cut - 1) * cap;

                                if (cut > 0)
                                    lab_total = random_page_cost * leaves + descent * cut +
                                        (cpu_index_tuple_cost + cpu_operator_cost) * linear;
                            }
                        }
'''
def patch(raw,original,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=gen.apply(raw,original.decode())
    start=code.index('\t\t\t\t\t\tif (n > 1 && k > 0)')
    end=code.index('\t\t\t\t\t}\n\t\t\t\t}\n',start)
    cost=FORM.replace('CUT','bt_lab_cut(index->indexoid, (int) leaves)' if v=='btseproot'else '(int) leaves')
    code=code[:start]+cost.replace('    ','\t')+code[end:]
    if v=='btseproot':
        pos=code.index('void\nbtcostestimate(PlannerInfo')
        code=code[:pos]+HELP.replace('    ','\t')+code[pos:]
    return gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')
def cap(b,ff=90):
    size=b*1024
    return (size-24-16-8-size*(100-ff)//100)//28
def price(n,m,s,l):
    return 4*m+.0025*(math.ceil(math.log2(n))+100)*s+.0075*max(0,m-s-1)*l+4.0125
