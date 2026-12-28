"""A single root page can reveal runs of equal int4 separator prefixes.
The use of these runs as a costing hint is heuristic, restricted to laboratory conditions."""
import hashlib,difflib
from pathlib import Path
INCLUDES=r'''#include "access/nbtree.h"
#include "access/xact.h"
#include "access/xlog.h"
#include "catalog/pg_opfamily_d.h"
'''
HELPER=r'''
/*
 * Count runs of first attributes on the single internal level. The first
 * downlink is minus infinity and carries no key. This does not count distinct
 * tenant values hidden between separators. No heap data is read here.
 */
static int
bt_one_level_runs(Relation idx, int *nkeys)
{
    Buffer buf;
    Page page;
    BTPageOpaque op;
    int runs = 0;
    int32 prev = 0;

    *nkeys = 0;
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
            Datum key;
            bool null;
            int32 value;

            if (!ItemIdIsNormal(line))
            {
                runs = 0;
                break;
            }
            it = (IndexTuple) PageGetItem(page, line);
            if (BTreeTupleGetNAtts(it, idx) < 1)
            {
                runs = 0;
                break;
            }
            key = index_getattr(it, 1, RelationGetDescr(idx), &null);
            if (null)
            {
                runs = 0;
                break;
            }
            value = DatumGetInt32(key);
            if (!runs || value != prev)
                runs++;
            prev = value;
            (*nkeys)++;
        }
    }
    _bt_relbuf(idx, buf);
    return runs;
}

'''
CALL=r'''
                /*
                 * Only probe a simple full index whose estimated leading
                 * domain would already have rejected the skip path.
                 */
                if (!isdefault && indexcol == 0 && iclause->indexcol == 1 &&
                    index->nkeycolumns == 2 && index->indexkeys[0] > 0 &&
                    index->indexkeys[1] > 0 && index->opfamily[0] == INTEGER_BTREE_FAM_OID &&
                    index->opcintype[0] == INT4OID && index->opcintype[1] == INT8OID &&
                    !index->hypothetical && index->indpred == NIL &&
                    index->rel->reloptkind == RELOPT_BASEREL && index->pages > 4 &&
                    ndistinct > index->pages && indexSkipQuals == NIL &&
                    root->parse->commandType == CMD_SELECT && !root->parse->hasRowSecurity &&
                    !root->parse->hasModifyingCTE && root->parse->rowMarks == NIL &&
                    !IsolationIsSerializable() && !RecoveryInProgress() &&
                    superuser() && all_rows_selectable(root, index->rel->relid, NULL))
                {
                    Relation idx = index_open(index->indexoid, NoLock);
                    int nkeys;
                    int runs = bt_one_level_runs(idx, &nkeys);

                    index_close(idx, NoLock);
                    if (runs > 0 && nkeys >= 4 && 2 * runs <= nkeys)
                        ndistinct = Min(ndistinct, (double) runs);
                }
'''
def patch(raw,v='btrootrun'):
    assert v=='btrootrun'
    assert hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=raw.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    entry='void\nbtcostestimate(PlannerInfo *root,'
    assert code.count(target)==code.count(entry)==1
    changed=code.replace('#include "access/table.h"',INCLUDES+'#include "access/table.h"',1)
    changed=changed.replace(entry,HELPER.strip('\n').replace('    ','\t')+'\n\n'+entry)
    changed=changed.replace(target,target+CALL.replace('    ','\t'))
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),changed.splitlines(True),'a/'+path,'b/'+path)).encode()
PROBE=r'''
#include "postgres.h"
#include "fmgr.h"
#include "miscadmin.h"
#include "access/genam.h"
#include "utils/rel.h"
#include "utils/builtins.h"
#include "catalog/pg_am_d.h"
PG_MODULE_MAGIC;
'''+INCLUDES+HELPER+r'''
PG_FUNCTION_INFO_V1(lab_root_runs);
Datum
lab_root_runs(PG_FUNCTION_ARGS)
{
    int nkeys,runs;
    Relation idx;
    if (!superuser() || IsolationIsSerializable() || RecoveryInProgress())
        elog(ERROR,"isolated experiment only");
    idx=index_open(PG_GETARG_OID(0), AccessShareLock);
    if (idx->rd_rel->relam!=BTREE_AM_OID || TupleDescAttr(idx->rd_att,0)->atttypid!=INT4OID)
        elog(ERROR,"requires int4 key");
    runs=bt_one_level_runs(idx,&nkeys);
    index_close(idx,AccessShareLock);
    PG_RETURN_TEXT_P(cstring_to_text(psprintf("%d %d",nkeys,runs)));
}
'''
def source():return PROBE
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
