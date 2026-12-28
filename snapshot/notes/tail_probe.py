"""Memory owned by the cached plan, after construction. Not the planner peak."""
import hashlib
if __package__:from . import reuse_probe as p
else:import reuse_probe as p
def source():
    return p.source().replace('PG_MODULE_MAGIC;',r'''#include "utils/memutils.h"
PG_MODULE_MAGIC;''').replace('    src=p->plansource;',r'''    src=p->plansource;
    if (src->gplan)
    {
        MemoryContextCounters m;
        MemoryContextMemConsumed(src->gplan->context,&m);
        ExplainPropertyUInteger("PlanUsed",NULL,m.totalspace-m.freespace,es);
        ExplainPropertyUInteger("PlanTotal",NULL,m.totalspace,es);
    }''')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
