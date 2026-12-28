"""Use the older target index instead of heap pg_class."""
if __package__:from . import prefix_cost as p
else:import prefix_cost as p
NAMES=['btgroupam','btgrowidx','btadvance']
LOAD=r'''    /* A later CREATE INDEX can refresh the table row count even when
     * the statistics of this column and this older index remain stale. */
    cat = SearchSysCache1(RELOID, ObjectIdGetDatum(index->indexoid));
    if (!HeapTupleIsValid(cat))
        return result;
    old = ((Form_pg_class) GETSTRUCT(cat))->reltuples;
    extra = index->tuples - old;
    ReleaseSysCache(cat);
'''
def patch(raw,old,v):
    base=p.patch(raw,old,p.NAMES[NAMES.index(v)])
    code=p.gen.apply(raw,base.decode())
    pos=code.index('btcost_growing_group(PlannerInfo')
    i=code.index('\tRangeTblEntry *rte;',pos)
    j=code.index('\tdouble',i)
    code=code[:i]+'\tHeapTuple\tcat;\n'+code[j:]
    i=code.index('\trte = planner_rt_fetch(',pos)
    j=code.index('\tif (old <',i)
    code=code[:i]+p.fmt(LOAD)+code[j:]
    if v=='btgroupam':
        code=code.replace('old * slot.numbers[0]','old / st->stadistinct')
        code=code.replace('as the largest previous group','as the mean previous group')
    return p.gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')
