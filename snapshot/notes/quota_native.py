"""Two stand-alone changes to btcostestimate. Use only MCV masses, no executor hook."""
import hashlib,difflib
from pathlib import Path
C=r'''
                /*
                 * Research hypothesis: when MCVs cover the entire old sample,
                 * model a fixed leading domain instead of extrapolating its
                 * fraction of a subsequently grown table. New groups and
                 * repeated sample values can both invalidate this assumption.
                 */
                if (!isdefault && indexcol == 0 && iclause->indexcol == 1 &&
                    index->nkeycolumns == 2 && index->indexkeys[0] > 0 &&
                    indexSkipQuals == NIL && index->indpred == NIL &&
                    index->rel->reloptkind == RELOPT_BASEREL &&
                    HeapTupleIsValid(vardata.statsTuple) &&
                    planner_rt_fetch(index->rel->relid, root)->securityQuals == NIL)
                {
                    Form_pg_statistic stats = (Form_pg_statistic) GETSTRUCT(vardata.statsTuple);
                    AttStatsSlot ss;

                    if (stats->stadistinct < 0 && stats->stanullfrac == 0 &&
                        get_attstatsslot(&ss, vardata.statsTuple, STATISTIC_KIND_MCV,
                                        InvalidOid, ATTSTATSSLOT_NUMBERS))
                    {
                        double mass = 0;

                        for (int j = 0; j < ss.nnumbers; j++)
                            mass += ss.numbers[j];
                        if (ss.nnumbers > 0 && mass >= 1.0 - 1e-6)
                            ndistinct = Min(ndistinct, (double) ss.nnumbers);
                        free_attstatsslot(&ss);
                    }
                }
'''
def patch(raw,v):
    assert v in ('btcount','btspan')
    assert hashlib.sha256(raw).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=raw.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    assert code.count(target)==1
    ext=C
    if v=='btspan':
        ext=ext.replace('ndistinct = Min(ndistinct, (double) ss.nnumbers);','''{
                                /* Optimistic: place the skip estimate on the
                                 * cheap side of the discontinuity at P pages. */
                                double span = Max(1.0, (double) index->pages - 1.0);

                                ndistinct = Min(ndistinct, Min((double) ss.nnumbers, span));
                            }''')
    changed=code.replace(target,target+ext.replace('    ','\t'))
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(code.splitlines(True),changed.splitlines(True),'a/'+path,'b/'+path)).encode()
if __name__=='__main__':
    import sys
    sys.stdout.buffer.write(patch(Path(sys.argv[1]).read_bytes(),sys.argv[2]))
