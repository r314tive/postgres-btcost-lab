"""Separate cost terms for ordered duplicate TIDs and a competing skip scan.
Diagnostic switches alter costs only. Fixed version never reads the root.
"""
import difflib,hashlib
NAMES=['btheap','btheapdiag']
HASH='87b10398b258b21c50b1e637f3f98aafa9e32db5b61fdeda6f1c56bb9281a157'
ARMS=['off','prev','order','unit','fit','joint']
HEAD=r'''#include "catalog/pg_am_d.h"
#include "catalog/pg_opfamily_d.h"
#include "utils/fmgroids.h"
'''
GATE=r'''/*
 * Private warm-cache test. One ordinary full-key text equality in a
 * single-scan SELECT, returning a single row after a second restriction.
 * Preserve selectivity and correlation. No OR/AND bitmap, index-only
 * path, SAOP, parallel scan or anticipated lossy bitmap.
 */
static bool
lab_ordered_text(PlannerInfo *root, IndexPath *ipath, double ntuples)
{
    IndexOptInfo *idx = ipath->indexinfo;
    IndexClause *ic;
    OpExpr     *op;
    Node       *arg;

    if (root->parse->commandType != CMD_SELECT || root->parse->limitCount ||
        root->parse->hasModifyingCTE || root->parse->hasRowSecurity ||
        root->parse->rowMarks != NIL || ipath->path.param_info ||
        ipath->path.pathtype != T_IndexScan || ipath->path.parallel_workers ||
        idx->rel->reloptkind != RELOPT_BASEREL || idx->rel->rows > 1 ||
        list_length(idx->rel->baserestrictinfo) != 2 || idx->rel->pages < 2 ||
        ntuples < 2 || ntuples > tbm_calculate_entries(work_mem * (Size) 1024) ||
        idx->relam != BTREE_AM_OID || idx->ncolumns != 1 ||
        idx->nkeycolumns != 1 || idx->hypothetical || idx->indpred != NIL ||
        idx->indexkeys[0] <= 0 || idx->opcintype[0] != TEXTOID ||
        idx->opfamily[0] != TEXT_BTREE_FAM_OID ||
        list_length(ipath->indexclauses) != 1)
        return false;
    ic = linitial_node(IndexClause, ipath->indexclauses);
    if (ic->indexcol != 0 || list_length(ic->indexquals) != 1 ||
        !IsA(ic->rinfo->clause, OpExpr))
        return false;
    op = (OpExpr *) ic->rinfo->clause;
    if (get_opcode(op->opno) != F_TEXTEQ || list_length(op->args) != 2)
        return false;
    arg = lsecond(op->args);
    return IsA(arg, Const) && !((Const *) arg)->constisnull;
}

'''
INDEX=r'''    if (LAB_ON && loop_count == 1 && !partial_path && !indexonly &&
        spc_random_page_cost == 4.0 && spc_seq_page_cost == 1.0 &&
        lab_ordered_text(root, path, tuples_fetched))
    {
        Cost        io = max_IO_cost + csquared * (min_IO_cost - max_IO_cost);
        Cost        cap = LAB_RATE * tuples_fetched;

LAB_ORDER        run_cost += Min(io, cap);
    }
    else
        run_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);'''
ORDER=r'''        if (strcmp(application_name, "lab_order") == 0)
        {
            double      pages = baserel->pages;
            double      p = Min(pages, ceil(2 * pages * tuples_fetched /
                                           (2 * pages + tuples_fetched)));

            cap = p * (p < 2 ? 4.0 : 4.0 - 3.0 * sqrt(p / pages));
        }
'''
BITMAP=r'''    if (LAB_BM && loop_count == 1 && !param_info && !path->parallel_workers &&
        spc_random_page_cost == 4.0 && spc_seq_page_cost == 1.0 &&
        IsA(bitmapqual, IndexPath) &&
        lab_ordered_text(root, (IndexPath *) bitmapqual, tuples_fetched))
        run_cost += Max(pages_fetched * cost_per_page,
                        LAB_RATE * tuples_fetched);
    else
        run_cost += pages_fetched * cost_per_page;'''
def patch(raw,v,stride,blend):
    assert hashlib.sha256(raw).hexdigest()==HASH and v in NAMES and blend.endswith(stride)
    s=raw.decode()
    code=s
    def sub(x,y):
        nonlocal code
        assert code.count(x)==1,(x,code.count(x))
        code=code.replace(x,y.replace('    ','\t'))
    diagnostic=v=='btheapdiag'
    head=HEAD+('#include "utils/guc.h"\n'if diagnostic else '')
    marker='#include "utils/tuplesort.h"\n'
    sub(marker,marker+head)
    marker=code[code.rindex('/*',0,code.index('void\ncost_index(')):code.index('void\ncost_index(')]
    sub(marker,GATE+marker)
    base='(BLCKSZ == 32768)'
    rate='spc_seq_page_cost'
    bits=base
    if diagnostic:
        bits='(strcmp(application_name, "lab_unit") == 0 ||\n         strcmp(application_name, "lab_fit") == 0 ||\n         strcmp(application_name, "lab_joint") == 0)'
        base=bits[:-1]+' ||\n         strcmp(application_name, "lab_order") == 0)'
        rate='(strcmp(application_name, "lab_fit") == 0 ? 0.937862 : 1.0)'
    sub('\trun_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);',
        INDEX.replace('LAB_ON',base).replace('LAB_RATE',rate).replace('LAB_ORDER',ORDER if diagnostic else ''))
    sub('\trun_cost += pages_fetched * cost_per_page;',BITMAP.replace('LAB_BM',bits).replace('LAB_RATE',rate))
    path='src/backend/optimizer/path/costsize.c'
    diff=''.join(difflib.unified_diff(s.splitlines(True),code.splitlines(True),'a/'+path,'b/'+path)).encode()
    if not diagnostic:return diff+stride
    data=blend.decode()
    assert data.count('random_page_cost == 4.0 &&')==1
    data=data.replace('#include "access/nbtree.h"','#include "access/nbtree.h"\n+#include "utils/guc.h"')
    data=data.replace('random_page_cost == 4.0 &&','random_page_cost == 4.0 &&\n+\t\t\t\t\t(strcmp(application_name, "lab_prev") == 0 ||\n+\t\t\t\t\t strcmp(application_name, "lab_joint") == 0) &&')
    for key,val in [('+100,10','+100,11'),('+7754,119','+7755,119'),('+7878,7','+7879,7'),('+7986,44','+7987,46'),('+8373,8','+8376,8')]:
        assert key+' @@' in data
        data=data.replace(key+' @@',val+' @@')
    return diff+data.encode()
