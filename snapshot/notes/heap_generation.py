"""Bind private full-sample counts to a relation's physical file.
Ordinary updates need separate freshness handling and can still defeat the check.
"""
import re
if __package__:from . import heap_localcost as hc
else:import heap_localcost as hc
TAG=r'''
            /* File id in two exactly representable words, even above 2^24. */
            if (stats->stakind[STATISTIC_NUM_SLOTS - 1] == 10402)
            {
                int         s = STATISTIC_NUM_SLOTS - 1;
                int         n = stats->numnumbers[s];
                Oid         file = inh ? InvalidOid : onerel->rd_rel->relfilenode;

                stats->stanumbers[s] = repalloc_array(stats->stanumbers[s], float4, n + 2);
                stats->stanumbers[s][n] = file >> 16;
                stats->stanumbers[s][n + 1] = file & 65535;
                stats->numnumbers[s] = n + 2;
            }
'''
GUARD=r'''static bool
lab_current_file(PlannerInfo *root, RelOptInfo *rel, AttStatsSlot *slot)
{
    RangeTblEntry *rte = planner_rt_fetch(rel->relid, root);
    HeapTuple   tuple;
    Oid         file;
    int         n = slot->nnumbers;

    if (rte->rtekind != RTE_RELATION || n < 4)
        return false;
    tuple = SearchSysCache1(RELOID, ObjectIdGetDatum(rte->relid));
    if (!HeapTupleIsValid(tuple))
        return false;
    file = ((Form_pg_class) GETSTRUCT(tuple))->relfilenode;
    ReleaseSysCache(tuple);
    return OidIsValid(file) && slot->numbers[n - 2] == (file >> 16) &&
        slot->numbers[n - 1] == (file & 65535);
}

'''
def apply(raw,piece):
    lines=raw.decode().splitlines(True)
    pos=0;out=[]
    for row in piece.splitlines(True)[2:]:
        if row.startswith('@@'):
            start=int(re.match(r'@@ -(\d+)',row)[1])-1
            assert start>=pos
            out.extend(lines[pos:start]);pos=start
        else:
            assert row[0]in '-+ '
            if row[0]!='+':
                assert row[1:]==lines[pos];pos+=1
            if row[0]!='-':out.append(row[1:])
    return ''.join(out+lines[pos:])
def patch(an,sel,prior):
    parts=re.split(r'(?m)(?=^--- a/src/)',prior.decode())
    assert len(parts)==5
    a=apply(an,parts[1]).replace('10401','10402')
    start=a.index('stats->compute_stats(stats,')
    end=a.index('totalrows);',start)+len('totalrows);')
    a=a[:end]+'\n'+TAG.replace('    ','\t')+a[end:]
    s=apply(sel,parts[2]).replace('10401','10402')
    start=s.index('/*\n * A query-conditional squared weight')
    s=s[:start]+GUARD.replace('    ','\t')+s[start:]
    old='mcv.nvalues + 1 == pages.nnumbers &&'
    assert s.count(old)==1
    s=s.replace(old,'mcv.nvalues + 3 == pages.nnumbers &&\n\t\t\t\tlab_current_file(root, rel, &pages) &&')
    return hc.diff(an.decode(),a,'commands/analyze.c')+hc.diff(sel.decode(),s,'utils/adt/selfuncs.c')+''.join(parts[3:]).encode()
