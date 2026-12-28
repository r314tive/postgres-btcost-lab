"""Lab prototype. Retain the number of heap blocks per MCV from a complete sample.
On demand, estimate query-conditional clustering in btcostestimate. No extra scan.
"""
import difflib,hashlib
if __package__:from . import heap_cost as h
else:import heap_cost as h
KIND=10401
ARMS=['off','unit','read','local','mix']
GATHER=r'''
            /*
             * One local extension slot, aligned with the MCV order above.
             * tupno is a rank among admitted values. It addresses rows
             * directly ONLY when all input values were admitted.
             */
            if (strcmp(application_name, "lab_collect") == 0 &&
                superuser() && stats->attrtypid == TEXTOID &&
                fetchfunc == std_fetch_func && stats->rows &&
                values_cnt == samplerows && totalrows == samplerows &&
                samplerows <= 1000000 && slot_idx + 2 < STATISTIC_NUM_SLOTS)
            {
                float4     *pages;
                int         slot = STATISTIC_NUM_SLOTS - 1;
                bool        good = true;

                old_context = MemoryContextSwitchTo(stats->anl_context);
                pages = palloc_array(float4, num_mcv + 1);
                pages[0] = samplerows;
                for (i = 0; i < num_mcv; i++)
                {
                    BlockNumber last = InvalidBlockNumber;
                    int         count = 0;

                    for (int j = 0; j < track[i].count; j++)
                    {
                        int         pos = values[track[i].first + j].tupno;
                        HeapTuple   tuple = stats->rows[pos];
                        BlockNumber blk;

                        if (!ItemPointerIsValid(&tuple->t_self))
                        {
                            good = false;
                            break;
                        }
                        blk = ItemPointerGetBlockNumber(&tuple->t_self);
                        if (last != InvalidBlockNumber && blk < last)
                            good = false;
                        if (blk != last)
                            count++;
                        last = blk;
                    }
                    pages[i + 1] = count;
                }
                MemoryContextSwitchTo(old_context);
                if (good && stats->stakind[slot] == 0)
                {
                    stats->stakind[slot] = 10401;
                    stats->staop[slot] = mystats->eqopr;
                    stats->stacoll[slot] = stats->attrcollid;
                    stats->stanumbers[slot] = pages;
                    stats->numnumbers[slot] = num_mcv + 1;
                }
            }
'''
LOOKUP=r'''/*
 * A query-conditional squared weight in the usual cost_index interpolation.
 * Diagnostic only. Neither MCV frequencies nor cardinalities are changed.
 */
static void
lab_local_weight(PlannerInfo *root, IndexPath *path, double loop_count,
                 GenericCosts *costs)
{
    IndexOptInfo *idx = path->indexinfo;
    RelOptInfo *rel = idx->rel;
    IndexClause *ic;
    OpExpr     *op;
    Const      *key;
    VariableStatData vardata;
    AttStatsSlot pages;
    AttStatsSlot mcv;
    double      T = rel->pages;
    double      n = clamp_row_est(costs->indexSelectivity * rel->tuples);

    if (loop_count != 1 || path->path.param_info || idx->hypothetical ||
        idx->indpred != NIL || idx->indexprs != NIL ||
        idx->ncolumns != 1 || idx->nkeycolumns != 1 ||
        idx->opcintype[0] != TEXTOID || idx->opfamily[0] != TEXT_BTREE_FAM_OID ||
        list_length(path->indexclauses) != 1 || rel->reloptkind != RELOPT_BASEREL ||
        root->parse->commandType != CMD_SELECT || root->parse->hasRowSecurity ||
        root->parse->hasModifyingCTE || root->parse->rowMarks != NIL ||
        root->parse->limitCount || T < 2 || n < 2 ||
        !superuser() || !all_rows_selectable(root, rel->relid, NULL))
        return;
    ic = linitial_node(IndexClause, path->indexclauses);
    if (ic->lossy || ic->indexcol != 0 || !IsA(ic->rinfo->clause, OpExpr) ||
        ic->rinfo->security_level != 0)
        return;
    op = (OpExpr *) ic->rinfo->clause;
    if (get_opcode(op->opno) != F_TEXTEQ || list_length(op->args) != 2 ||
        !IsA(linitial(op->args), Var) || !IsA(lsecond(op->args), Const) ||
        op->inputcollid != idx->indexcollations[0] ||
        !OidIsValid(op->inputcollid) ||
        !pg_newlocale_from_collation(op->inputcollid)->deterministic)
        return;
    key = lsecond_node(Const, op->args);
    if (key->constisnull || key->consttype != TEXTOID)
        return;
    examine_indexcol_variable(root, idx, 0, &vardata);
    if (HeapTupleIsValid(vardata.statsTuple) &&
        statistic_proc_security_check(&vardata, F_TEXTEQ) &&
        get_attstatsslot(&pages, vardata.statsTuple, 10401, op->opno,
                         ATTSTATSSLOT_NUMBERS))
    {
        if (get_attstatsslot(&mcv, vardata.statsTuple, STATISTIC_KIND_MCV,
                             op->opno, ATTSTATSSLOT_VALUES))
        {
            if (mcv.nvalues + 1 == pages.nnumbers &&
                pages.numbers[0] == rel->tuples)
            {
                for (int j = 0; j < mcv.nvalues; j++)
                {
                    if (DatumGetBool(DirectFunctionCall2Coll(texteq, op->inputcollid,
                                                            key->constvalue, mcv.values[j])))
                    {
                        double      obs = pages.numbers[j + 1];
                        double      low = ceil(T * costs->indexSelectivity);
                        double      high = Min(T, ceil(2 * T * n / (2 * T + n)));

                        if (high > low && obs >= 1 && obs <= Min(T, n) &&
                            strcmp(application_name, "lab_read") != 0)
                        {
                            double      w = (high - obs) / (high - low);

                            costs->indexCorrelation = sqrt(Max(0.0, Min(1.0, w)));
                        }
                        break;
                    }
                }
            }
            free_attstatsslot(&mcv);
        }
        free_attstatsslot(&pages);
    }
    ReleaseVariableStats(vardata);
}

'''
CALL=r'''    if (strcmp(application_name, "lab_local") == 0 ||
        strcmp(application_name, "lab_mix") == 0 ||
        strcmp(application_name, "lab_read") == 0)
        lab_local_weight(root, path, loop_count, &costs);

'''
def diff(s,v,path):
    path='src/backend/'+path
    return ''.join(difflib.unified_diff(s.splitlines(True),v.splitlines(True),'a/'+path,'b/'+path)).encode()
def patch(an,sel,heap,am):
    assert hashlib.sha256(an).hexdigest()=='afc755b71a1948c3d5c2b9424b40038bd93af0ee84e93cdb4f146acc556b937e'
    assert hashlib.sha256(sel).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    assert heap.endswith(am)
    a=an.decode()
    needle='\t\t\tstats->numvalues[slot_idx] = num_mcv;\n'
    assert a.count(needle)==1
    v=a.replace(needle,needle+GATHER.replace('    ','\t'))
    s=sel.decode()
    i=s.index('void\nbtcostestimate(PlannerInfo')
    pos=s.index('\t*indexStartupCost = costs.indexStartupCost;',i)
    w=s[:i]+LOOKUP.replace('    ','\t')+s[i:pos]+CALL.replace('    ','\t')+s[pos:]
    w=w.replace('#include "access/table.h"','#include "access/table.h"\n#include "utils/guc.h"\n#include "catalog/pg_opfamily_d.h"\n#include "utils/fmgrprotos.h"',1)
    cost=heap[:-len(am)].decode()
    assert cost.count('(BLCKSZ == 32768)')==2
    cost=cost.replace('(BLCKSZ == 32768)','(strcmp(application_name, "lab_unit") == 0 || strcmp(application_name, "lab_mix") == 0)')
    cost=cost.replace('+#include "utils/fmgroids.h"','+#include "utils/fmgroids.h"\n+#include "utils/guc.h"')
    def shift(m):return '+'+str(int(m[1])+int(m[1]!='109'))+','+str(int(m[2])+int(m[1]=='109'))+' @@'
    import re
    cost=re.sub(r'\+(\d+),(\d+) @@',shift,cost)
    return diff(a,v,'commands/analyze.c')+diff(s,w,'utils/adt/selfuncs.c')+cost.encode()+am
