"""Unseen equality in a fully enumerated column after relation growth."""
import hashlib
if __package__:from . import heap_generation as gen
else:import heap_generation as gen
NAMES=['btgrowam','btgrow','btprefix']
HEADER=r'''/*
 * Private research prototype for a new group after relation growth.
 * A previous MCV list covering all estimated distinct values can give
 * a vanishing estimate for an old miss. Contrast a singleton with a
 * group as large as the largest previous group, capped by estimated
 * growth. Neither scenario is a bound for an arbitrary distribution.
 */
static double
btcost_growing_group(PlannerInfo *root, IndexPath *path)
{
    RangeTblEntry *rte;
    Relation    heap;
    double      old;
    double      extra;
'''
HELP=r'''    rte = planner_rt_fetch(index->rel->relid, root);
    if (rte->rtekind != RTE_RELATION)
        return result;
    heap = table_open(rte->relid, NoLock);
    old = heap->rd_rel->reltuples;
    extra = (heap->rd_rel->relpages > 0 && index->rel->pages > heap->rd_rel->relpages)
        ? index->tuples - old : 0.0;
    table_close(heap, NoLock);
    if (old < 2.0 || extra <= 1.0)
        return result;

    examine_variable(root, (Node *) var, index->rel->relid, &data);
    if (data.acl_ok && HeapTupleIsValid(data.statsTuple))
    {
        Form_pg_statistic st = (Form_pg_statistic) GETSTRUCT(data.statsTuple);
        AttStatsSlot slot;

        if (st->stanullfrac == 0 && st->stadistinct > 0 &&
            get_attstatsslot(&slot, data.statsTuple, STATISTIC_KIND_MCV,
                             op->opno, ATTSTATSSLOT_NUMBERS))
        {
            if (slot.nnumbers == st->stadistinct && slot.stacoll == op->inputcollid)
            {
                double      high = Min(extra, old * slot.numbers[0]);

                if (high > 1.0)
                    result = rint(sqrt(high));
            }
            free_attstatsslot(&slot);
        }
    }
    ReleaseVariableStats(data);
    return result;
}

'''
CALL=r'''    if (loop_count == 1.0 &&
        clamp_row_est(costs.indexSelectivity * index->tuples) == 1.0)
    {
        double      matches = btcost_growing_group(root, path);

        if (matches > 1.0)
        {
            double      per_scan = rint(matches / costs.num_sa_scans);

            if (per_scan > costs.numIndexTuples)
            {
                costs.numIndexTuples = per_scan;
                genericcostestimate(root, path, loop_count, &costs);
            }
            costs.indexSelectivity = Max(costs.indexSelectivity,
                                         matches / index->tuples);
        }
    }

'''
AM=r'''
        if (loop_count == 1.0 && btreeSelectivity * index->tuples <= 1.0)
        {
            double      matches = btcost_growing_group(root, path);

            if (matches > 1.0)
                numIndexTuples = Max(numIndexTuples, matches);
        }
'''
def fmt(s):return s.replace('    ','\t')
def patch(raw,old,v):
    assert v in NAMES and hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    assert hashlib.sha256(old).hexdigest()=='56c70ba0f8e24743a189c47f7f9ab36afda309994cdc2744466624788b190e5a'
    project=gen.apply(raw,old.decode())
    body=project.split('\nbtcost_parameter_mix(PlannerInfo',1)[1].split('\n{\n',1)[1].split('\t*keyno =',1)[0]
    body=body.replace('Param','Const').replace('param->paramkind != PARAM_EXTERN || param->paramtype','param->constisnull || param->consttype')
    body=body.replace('|| baseline <= 0.0', '''||
        path->path.param_info || index->rel->reloptkind != RELOPT_BASEREL ||
        root->parse->commandType != CMD_SELECT || root->parse->hasRowSecurity ||
        root->parse->hasModifyingCTE || root->parse->rowMarks != NIL'''.replace('    ','\t'))
    body=body.replace('!op_strict(op->opno)','var->varcollid != op->inputcollid ||\n\t\tget_opcode(op->opno) != F_TEXTEQ')
    body=body.replace('result = 0.0;', 'result = 1.0;')
    assert all(t not in body for t in ['baseline','PARAM_EXTERN','paramtype','*keyno'])
    code=project if v=='btprefix' else raw.decode()
    head,tail=code.split('void\nbtcostestimate(PlannerInfo')
    helper=fmt(HEADER)+body+fmt(HELP)
    if v=='btgrowam':
        helper=helper.replace('rint(sqrt(high))','rint(high)')
        key='\t\tnumIndexTuples = btreeSelectivity * index->rel->tuples;\n'
        assert tail.count(key)==1
        tail=tail.replace(key,key+fmt(AM))
    else:
        pos=tail.index('\t/*\n\t * Add a CPU-cost component to represent the costs of initial btree')
        tail=tail[:pos]+fmt(CALL)+tail[pos:]
    return gen.hc.diff(raw.decode(),head+helper+'void\nbtcostestimate(PlannerInfo'+tail,'utils/adt/selfuncs.c')
