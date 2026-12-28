"""Two restricted skip scan alternatives for the warm 9a96fa1f laboratory.
No result, page inventory or table-specific names are used by the server.
"""
import difflib,hashlib
if __package__:from . import quota_root as root
else:import quota_root as root
NAMES=['btdensegate','btdenseprice']
HELPER=root.HELPER.replace('bt_one_level_runs','bt_sparse_runs').replace('    int32 prev = 0;',r'''    int32 prev = 0;
    bool single = false;
    bool pending = false;
    bool risk = false;''').replace('''            if (!runs || value != prev)
                runs++;''',r'''            if (!runs || value != prev)
            {
                /*
                 * Only now do we know that the previous separator
                 * value occurred just once. A pair of adjacent singletons
                 * with a numerical gap could hide a linear scan.
                 */
                risk |= pending && single;
                pending = single && ((int64) value - (int64) prev > 1);
                single = true;
                runs++;
            }
            else
                single = false;''').replace('    return runs;','    return (risk || (pending && single)) ? 0 : runs;')
CALL=root.CALL.replace('bt_one_level_runs','bt_sparse_runs').replace(
    'index->nkeycolumns == 2 &&',r'''index->nkeycolumns == 2 && index->ncolumns == 2 &&
                    index->reverse_sort != NULL && !index->reverse_sort[0] && !index->reverse_sort[1] &&
                    index->opfamily[1] == INTEGER_BTREE_FAM_OID &&
                    list_length(path->indexclauses) == 1 &&
                    list_length(iclause->indexquals) == 1 &&
                    IsA(iclause->rinfo->clause, OpExpr) &&
                    get_opcode(((OpExpr *) iclause->rinfo->clause)->opno) == F_INT8EQ &&
                   ''')
def patch(raw,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=raw.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    entry='void\nbtcostestimate(PlannerInfo *root,'
    assert code.count(target)==code.count(entry)==1
    changed=code.replace('#include "access/table.h"',root.INCLUDES+'#include "access/table.h"',1)
    changed=changed.replace(entry,HELPER.strip('\n').replace('    ','\t')+'\n\n'+entry)
    call=CALL
    if v=='btdenseprice':
        call=call.replace('if (!isdefault','if (random_page_cost == 4.0 && !isdefault').replace(
            '                        ndistinct = Min(ndistinct, (double) runs);',r'''                    {
                        ndistinct = Min(ndistinct, (double) runs);
                        /* Local warm-cache calibration. Not portable. */
                        lab_floor = 224.0 + 6.0 * runs;
                    }''')
        intro,body=changed.split(entry)
        body=body.replace('\tCost\t\tdescentCost;', '\tCost\t\tdescentCost;\n\tCost\t\tlab_floor = 0.0;',1)
        body=body.replace('\t*indexTotalCost = costs.indexTotalCost;', '\t*indexTotalCost = Max(costs.indexTotalCost, lab_floor);',1)
        changed=intro+entry+body
        assert 'lab_floor = 0' in changed and '224.0' in call and 'lab_floor);'in changed
    changed=changed.replace(target,target+call.replace('    ','\t'))
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),changed.splitlines(True),'a/'+path,'b/'+path)).encode()
if __name__=='__main__':
    import sys
    from pathlib import Path
    sys.stdout.buffer.write(patch(Path(sys.argv[1]).read_bytes(),sys.argv[2]))
