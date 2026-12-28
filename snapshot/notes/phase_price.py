"""Explore one-level traversal estimation in btcostestimate. Local warm-price units."""
import difflib,hashlib
if __package__:from . import density_cost as c
else:import density_cost as c
NAMES=['btphaseprice','btphaseboth']
HELPER=r'''
/*
 * Approximate the search pattern by the one internal level, assuming
 * adjacent dense leading values and no hidden long gap. No access to
 * leaf buffers. Private experiment, static two-column int4/int8 index.
 */
static Cost
bt_lab_phase(Relation idx, double tuples, int64 target)
{
    Buffer      buf;
    Page        page;
    BTPageOpaque op;
    int         visits = 0;
    int         searches = 0;
    int         linear = 0;
    int         prev = 0;
    int64       want = 0;
    Cost        result = 0;
    enum { SEEK, CHECK_NEXT, OPEN_NEXT } mode = SEEK;

    buf = _bt_getroot(idx, NULL, BT_READ);
    if (!BufferIsValid(buf))
        return 0;
    page = BufferGetPage(buf);
    op = BTPageGetOpaque(page);
    if (P_ISROOT(op) && P_LEFTMOST(op) && P_RIGHTMOST(op) &&
        !P_IGNORE(op) && !P_INCOMPLETE_SPLIT(op) && op->btpo_level == 1)
    {
        OffsetNumber maxoff = PageGetMaxOffsetNumber(page);

        for (OffsetNumber j = P_FIRSTDATAKEY(op) + 1; j <= maxoff; j++)
        {
            ItemId line = PageGetItemId(page, j);
            IndexTuple it;
            int         attrs;
            bool        nil;
            int32       tenant;
            int64       id = 0;
            bool        before;

            if (!ItemIdIsNormal(line))
                goto done;
            it = (IndexTuple) PageGetItem(page, line);
            attrs = BTreeTupleGetNAtts(it, idx);
            if (attrs < 1 || attrs > 2 || BTreeTupleGetHeapTID(it) != NULL)
                goto done;
            tenant = DatumGetInt32(index_getattr(it, 1, RelationGetDescr(idx), &nil));
            if (nil || (visits && ((int64) tenant - prev > 1 || tenant < prev)))
                goto done;
            prev = tenant;
            if (attrs == 2)
            {
                Datum key = index_getattr(it, 2, RelationGetDescr(idx), &nil);

                if (nil)
                    goto done;
                id = DatumGetInt64(key);
            }

            /* A full equal separator goes right on a fresh descent. */
            before = tenant < want || (tenant == want &&
                     (attrs == 1 || id < target || (mode == SEEK && id == target)));
            if (visits && mode == SEEK && before)
                continue;
            visits++;
            if (mode == CHECK_NEXT && before)
            {
                mode = SEEK;
                continue;
            }
            if (mode == SEEK)
                searches++;
            else
                linear++;
            want = (int64) tenant + (attrs == 2 && id > target);
            if (attrs == 2 && id == target)
                mode = OPEN_NEXT;
            else if (attrs == 2 && mode == SEEK)
                mode = SEEK;
            else
                mode = CHECK_NEXT;
        }
        visits++;
        if (mode == SEEK)
            searches++;
        if (maxoff >= 5 && tuples >= maxoff)
        {
            double      positions = linear * (tuples / maxoff);

            /* Locally calibrated cost, not a physical time unit. */
            result = (BLCKSZ == 8192 ? 2.0 : 0.9) * searches +
                     0.25 * (visits - searches) +
                     (BLCKSZ == 8192 ? 0.015 : 0.005) * positions;
        }
    }
done:
    _bt_relbuf(idx, buf);
    return result;
}

'''
CALL=c.CALL.split('                    Relation idx =')[0].replace('if (!isdefault','if ((BLCKSZ == 8192 || BLCKSZ == 32768) && random_page_cost == 4.0 &&\n                    loop_count == 1.0 && !path->path.param_info && !isdefault')+r'''                    OpExpr *expr = (OpExpr *) iclause->rinfo->clause;
                    Node *arg = (Node *) lsecond(expr->args);

                    if (IsA(arg, Const) && ((Const *) arg)->consttype == INT8OID &&
                        !((Const *) arg)->constisnull)
                    {
                        Relation idx = index_open(index->indexoid, NoLock);

                        lab_phase = bt_lab_phase(idx, index->tuples,
                                                 DatumGetInt64(((Const *) arg)->constvalue));
                        index_close(idx, NoLock);
                    }
                }
'''
def patch(raw,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=raw.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    entry='void\nbtcostestimate(PlannerInfo *root,'
    assert code.count(target)==code.count(entry)==1
    head,body=code.split(entry)
    head=head.replace('#include "access/table.h"',c.root.INCLUDES+'#include "access/table.h"',1)
    helper=HELPER if v=='btphaseprice'else HELPER.replace('0.015 : 0.005','0.0015 : 0.0005')
    head+=helper.strip('\n').replace('    ','\t')+'\n\n'
    body=body.replace('\tCost\t\tdescentCost;', '\tCost\t\tdescentCost;\n\tCost\t\tlab_phase = 0.0;',1)
    body=body.replace('\t*indexTotalCost = costs.indexTotalCost;', '''\t*indexTotalCost = costs.indexTotalCost;
\tif (lab_phase > 0.0 && costs.indexSelectivity * index->tuples <= 1.5)
\t\t*indexTotalCost = Max(costs.indexStartupCost, lab_phase);''',1)
    body=body.replace(target,target+CALL.replace('    ','\t'))
    assert 'lab_phase = 0' in body and 'lab_phase);'in body
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),(head+entry+body).splitlines(True),'a/'+path,'b/'+path)).encode()
def predict(pivots,id):
    mode='seek'
    S=V=F=0
    prev=want=None
    for tenant,value in pivots:
        if prev is not None and tenant-prev not in (0,1):return None
        prev=tenant
        before=want is not None and (tenant<want or (tenant==want and (value is None or value<id or (mode=='seek' and id==value))))
        if mode=='seek' and before:continue
        V+=1
        if mode=='check' and before:
            mode='seek'
            continue
        S+=int(mode=='seek')
        F+=int(mode!='seek')
        want=tenant+int(value is not None and value>id)
        mode='open' if value==id else 'seek' if mode=='seek' and value is not None else 'check'
    return F,S+int(mode=='seek'),V+1
