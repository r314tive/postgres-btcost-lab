"""Price two trajectories at the root and inspect one leaf on demand."""
import difflib,hashlib
if __package__:from . import phase_price as price
else:import phase_price as price
NAMES=['btfirstpeek','btfirstboth','btfirstmax']
LEAF=r'''
/* Only used for a static two-column int4/int8 B-tree in the lab. */
static bool
lab_pair(Relation idx, Page page, OffsetNumber off, int32 *tenant, int64 *id)
{
    ItemId      line = PageGetItemId(page, off);
    IndexTuple  it;
    bool        nil;
    Datum       key;

    if (!ItemIdIsNormal(line))
        return false;
    it = (IndexTuple) PageGetItem(page, line);
    if ((off == P_HIKEY) != BTreeTupleIsPivot(it) ||
        BTreeTupleIsPosting(it) || BTreeTupleGetNAtts(it, idx) != 2)
        return false;
    *tenant = DatumGetInt32(index_getattr(it, 1, RelationGetDescr(idx), &nil));
    if (nil)
        return false;
    key = index_getattr(it, 2, RelationGetDescr(idx), &nil);
    if (nil)
        return false;
    *id = DatumGetInt64(key);
    return true;
}

/*
 * Given g, advance on the first tuple strictly beyond (g,target).
 * A jump to a new group and past its end may count as a single event.
 * Treat the full high key as a final virtual item. No parent lock here.
 */
static int
lab_fourth(Relation idx, BlockNumber child, BlockNumber right, int32 group, int64 value, int64 target)
{
    Buffer      buf = _bt_getbuf(idx, child, BT_READ);
    Page        page = BufferGetPage(buf);
    BTPageOpaque op = BTPageGetOpaque(page);
    OffsetNumber pos = P_FIRSTDATAKEY(op);
    OffsetNumber maxoff = PageGetMaxOffsetNumber(page);
    int         result = -1;
    int32       tenant;
    int64       id;

    if (!P_ISLEAF(op) || P_IGNORE(op) || !P_LEFTMOST(op) || P_RIGHTMOST(op) ||
        P_INCOMPLETE_SPLIT(op) || op->btpo_next != right || maxoff < pos ||
        !lab_pair(idx, page, P_HIKEY, &tenant, &id) ||
        tenant != group || id != value ||
        !lab_pair(idx, page, pos, &tenant, &id))
        goto done;
    if ((int64) group - tenant + (value > target) <= 2)
    {
        result = 0;
        goto done;
    }
    for (int step = 1; step <= 3; step++)
    {
        int64       want = (int64) tenant + (id > target);
        OffsetNumber lo = pos + 1;
        OffsetNumber end = maxoff + 1;

        if (group < want || (group == want && value <= target))
        {
            result = 0;
            goto done;
        }
        /* A further event is certain, even if it is the high key. */
        if (step == 3)
        {
            result = 1;
            goto done;
        }
        while (lo < end)
        {
            OffsetNumber mid = (lo + end) / 2;

            if (!lab_pair(idx, page, mid, &tenant, &id))
                goto done;
            if (tenant < want || (tenant == want && id <= target))
                lo = mid + 1;
            else
                end = mid;
        }
        if (lo > maxoff)
        {
            result = 0;
            goto done;
        }
        pos = lo;
        if (!lab_pair(idx, page, pos, &tenant, &id))
            goto done;
    }
done:
    _bt_relbuf(idx, buf);
    return result;
}
'''
STATES=r'''
typedef struct LabState
{
    int         visits;
    int         searches;
    int         linear;
    int64       want;
    enum { LAB_SEEK, LAB_CHECK, LAB_OPEN } mode;
} LabState;

static inline void
lab_step(LabState *s, int32 tenant, int64 id, bool full, int64 target, bool fourth)
{
    bool        before = tenant < s->want || (tenant == s->want &&
                         (!full || id < target || (s->mode == LAB_SEEK && id == target)));

    if (s->visits && s->mode == LAB_SEEK && before)
        return;
    s->visits++;
    if (s->mode == LAB_CHECK && before)
    {
        s->mode = LAB_SEEK;
        return;
    }
    if (s->mode == LAB_SEEK)
        s->searches++;
    else
        s->linear++;
    s->want = (int64) tenant + (full && id > target);
    if (full && id == target)
        s->mode = LAB_OPEN;
    else if (full && s->mode == LAB_SEEK && !fourth)
        s->mode = LAB_SEEK;
    else
        s->mode = LAB_CHECK;
}

static Cost
lab_rate(LabState *s, double fill)
{
    int searches = s->searches + (s->mode == LAB_SEEK);

    return (BLCKSZ == 8192 ? 2.0 : 0.9) * searches +
           0.25 * (s->visits + 1 - searches) +
           (BLCKSZ == 8192 ? 0.015 : 0.005) * s->linear * fill;
}
'''
HEAD=r'''
static Cost
bt_lab_phase(Relation idx, double tuples, int64 target)
{
    Buffer      buf;
    Page        page;
    BTPageOpaque op;
    int         prev = 0;
    int         n = 0;
    LabState    a = {0};
    LabState    b = {0};
    Cost        low = 0;
    Cost        other = 0;
    bool        heapkeyspace;
    bool        allequalimage;
    BlockNumber child = P_NONE;
    BlockNumber right = P_NONE;
    int32       group = 0;
    int64       value = 0;
'''
TAIL=r'''
            if (!n)
            {
                ItemId first = PageGetItemId(page, P_FIRSTDATAKEY(op));

                if (!ItemIdIsNormal(first))
                    goto done;
                child = BTreeTupleGetDownLink((IndexTuple) PageGetItem(page, first));
                right = BTreeTupleGetDownLink(it);
                group = tenant;
                value = id;
            }
            lab_step(&a, tenant, id, attrs == 2, target, false);
            lab_step(&b, tenant, id, attrs == 2, target, n == 0);
            n++;
        }
        if (maxoff >= 5 && tuples >= maxoff)
        {
            low = lab_rate(&a, tuples / maxoff);
            other = lab_rate(&b, tuples / maxoff);
        }
    }
done:
    _bt_relbuf(idx, buf);
    if (low != other && child != P_NONE && BlockNumberIsValid(child))
    {
        int         fourth = lab_fourth(idx, child, right, group, value, target);

        return fourth < 0 ? 0 : fourth ? other : low;
    }
    return low;
}
'''
def helper(v):
    start=price.HELPER.index('    buf = _bt_getroot')
    end=price.HELPER.index('            /* A full equal separator')
    core=price.HELPER[start:end].replace('(visits &&','(n &&').replace('            bool        before;\n','')
    core='    _bt_metaversion(idx, &heapkeyspace, &allequalimage);\n    if (!heapkeyspace)\n        return 0;\n'+core
    if v=='btfirstmax':
        head=HEAD.split('    BlockNumber child')[0]
        tail=TAIL[TAIL.index('            lab_step(&a'):]
        tail=tail.split('    if (low != other')[0]+'    return Max(low, other);\n}\n'
        return STATES+head+core+tail
    out=LEAF+STATES+HEAD+core+TAIL
    return out if v=='btfirstpeek'else out.replace('0.015 : 0.005','0.0015 : 0.0005')
def patch(raw,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=raw.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    entry='void\nbtcostestimate(PlannerInfo *root,'
    assert code.count(target)==code.count(entry)==1
    head,body=code.split(entry)
    head=head.replace('#include "access/table.h"',price.c.root.INCLUDES+'#include "access/table.h"',1)
    head+=helper(v).strip('\n').replace('    ','\t')+'\n\n'
    body=body.replace('\tCost\t\tdescentCost;', '\tCost\t\tdescentCost;\n\tCost\t\tlab_phase = 0.0;',1)
    body=body.replace('\t*indexTotalCost = costs.indexTotalCost;', '''\t*indexTotalCost = costs.indexTotalCost;
\tif (lab_phase > 0.0 && costs.indexSelectivity * index->tuples <= 1.5)
\t\t*indexTotalCost = Max(costs.indexStartupCost, lab_phase);''',1)
    body=body.replace(target,target+price.CALL.replace('    ','\t'))
    assert 'lab_phase = 0' in body and 'lab_phase);'in body
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),(head+entry+body).splitlines(True),'a/'+path,'b/'+path)).encode()
