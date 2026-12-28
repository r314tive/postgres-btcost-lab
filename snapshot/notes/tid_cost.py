"""Separate charge for candidate tuples and page transitions. The diagnostic
binary uses the earlier private 10402 slot on controlled full-sample fixtures.
Only 'one' changes the correlation returned by btcostestimate. 'plain' and
'prior' are disentangled controls without the additional pg_statistic lookup."""
import re,hashlib
if __package__:from . import heap_cost as h,heap_localcost as m,heap_generation as gen
else:import heap_cost as h,heap_localcost as m,heap_generation as gen
ARMS=['off','unit','one','read','tid','fast','prior','plain']
KIND=10402
PROTO='extern double lab_mcv_pages(PlannerInfo *root, IndexPath *path, double n);\n'
ONE=r'''    /* Preserve signed correlation except for a strictly cheaper I/O term.
     * Bypass the statistics lookup for more than one candidate per heap page. */
    if (strcmp(application_name, "lab_one") == 0 && loop_count == 1)
    {
        double      n = clamp_row_est(costs.indexSelectivity * path->indexinfo->rel->tuples);
        double      T = path->indexinfo->rel->pages;

        if (n <= T && n >= 2)
        {
            double      obs = lab_mcv_pages(root, path, n);
            double      low = ceil(T * costs.indexSelectivity);
            double      high = Min(T, ceil(2 * T * n / (2 * T + n)));

            if (obs > 0 && high > low)
            {
                double      w = Max(0.0, Min(1.0, (high - obs) / (high - low)));

                if (w > costs.indexCorrelation * costs.indexCorrelation)
                    costs.indexCorrelation = copysign(sqrt(w), costs.indexCorrelation);
            }
        }
    }

'''
PRICER=r'''/*
 * Private warm-cache test only. D is the number of distinct heap blocks
 * among all candidates, not an EXPLAIN measurement at planning time.
 */
static Cost
lab_tid_cost(PlannerInfo *root, IndexPath *ipath, double m, Cost io, bool bitmap)
{
    double      pages = ipath->indexinfo->rel->pages;
    double      charge = 0.625 * m;
    double      d = -1;

    if (strcmp(application_name, "lab_plain") == 0)
        return bitmap ? Max(io, charge) : charge;
    if (strcmp(application_name, "lab_prior") == 0)
        d = Min(pages, ceil(2 * pages * m / (2 * pages + m)));
    else if (strcmp(application_name, "lab_fast") == 0 && bitmap)
        d = Min(m, pages);
    else if (strcmp(application_name, "lab_unit") != 0)
        d = lab_mcv_pages(root, ipath, m);

    if (d < 1 || strcmp(application_name, "lab_read") == 0)
        return bitmap ? Max(io, m) : Min(io, m);
    charge += d;
    return bitmap ? Max(io, charge) : charge;
}

'''
def patch(raw,an,sel,prior):
    assert hashlib.sha256(raw).hexdigest()==h.HASH
    bits=re.split(r'(?m)(?=^--- a/src/)',prior.decode())
    assert len(bits)==5
    def fmt(x):return x.replace('    ','\t')
    # Reuse the exact ANALYZE part and checks for file id, ACLs and collation.
    a=gen.apply(an,bits[1])
    s=gen.apply(sel,bits[2])
    i=s.index('/*\n * A query-conditional squared weight')
    j=s.index('void\nbtcostestimate(',i)
    body=s[s.index('IndexOptInfo *idx = path->indexinfo;',i):s.index('double',s.index('pages.numbers[j + 1];',i))]
    body=re.sub(r'double\s+n = clamp_row_est\(costs->indexSelectivity \* rel->tuples\);','double      result = -1;',body)
    body=body.replace('loop_count != 1 || ','').replace('return;','return -1;').rstrip()
    assert 'costs->' not in body and 'lab_current_file' in body and 'result = -1;' in body
    start='double\nlab_mcv_pages(PlannerInfo *root, IndexPath *path, double n)\n{\n\t'
    end=s[s.index('break;',s.index('pages.numbers[j + 1];',i)):j]
    end=end.replace('ReleaseVariableStats(vardata);','ReleaseVariableStats(vardata);\n\treturn result;')
    s=s[:i]+PROTO+'\n'+start+body+fmt('\n\n                        if (obs >= 1 && obs <= Min(T, n))\n                            result = obs;\n                        ')+end+s[j:]
    assert fmt(m.CALL) in s
    s=s.replace(fmt(m.CALL),fmt(ONE))
    c=raw.decode()
    def sub(x,y):
        nonlocal c
        assert c.count(x)==1,x
        c=c.replace(x,fmt(y))
    marker='#include "utils/tuplesort.h"\n'
    sub(marker,marker+h.HEAD+'#include "utils/guc.h"\n\n'+PROTO)
    marker=c[c.rindex('/*',0,c.index('void\ncost_index(')):c.index('void\ncost_index(')]
    sub(marker,h.GATE+PRICER+marker)
    cond='('+' ||\n         '.join('strcmp(application_name, "lab_'+key+'") == 0' for key in ARMS if key not in ('off','one'))+')'
    index=h.INDEX[:h.INDEX.index('        Cost        cap')]+'''        run_cost += lab_tid_cost(root, path, tuples_fetched, io, false);
    }
    else
        run_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);'''
    bitmap=h.BITMAP[:h.BITMAP.index('        run_cost += Max')]+'''        run_cost += lab_tid_cost(root, (IndexPath *) bitmapqual, tuples_fetched,
                                 pages_fetched * cost_per_page, true);
    else
        run_cost += pages_fetched * cost_per_page;'''
    sub('\trun_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);',index.replace('LAB_ON',cond))
    sub('\trun_cost += pages_fetched * cost_per_page;',bitmap.replace('LAB_BM',cond))
    return m.diff(an.decode(),a,'commands/analyze.c')+m.diff(sel.decode(),s,'utils/adt/selfuncs.c')+m.diff(raw.decode(),c,'optimizer/path/costsize.c')+bits[4].encode()
