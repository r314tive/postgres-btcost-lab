"""Independent candidate. No extra ANALYZE slot, no reading tree pages.
Compare changing only the skip-scan term to the same charged heap policy."""
import hashlib
ARMS=['off','unit','prior','fit','flat','scale','retain']
RUNS=9
def fmt(x):return x.replace('    ','\t')
def modes(keys):
    return '('+' ||\n                     '.join('strcmp(application_name, "lab_'+key+'") == 0' for key in keys)+')'
PRICE=r'''                        double      n = index->tuples;
                        double      pages = index->pages;
                        double      k = ndistinct;

                        if (n > 1 && k > 0)
                        {
                            Cost        total = 2.0 * pages + 0.00625 * n +
                                                0.25 * Min(k, n / 32.0);

                            if (strcmp(application_name, "lab_flat") == 0)
                                total = 2.0 * pages + 0.014 * n;
                            else if (strcmp(application_name, "lab_scale") == 0)
                                total *= Min(1.0, (k + 1.0) / pages);
                            else if (strcmp(application_name, "lab_retain") == 0 &&
                                     k + 1.0 <= pages)
                                total = 0.0;
                            lab_total = total;
                        }
                    }
                }
'''
def patch(raw,sel,stride):
    if __package__:from . import heap_cost as h,heap_localcost as m,phase_price as p
    else:import heap_cost as h,heap_localcost as m,phase_price as p
    assert hashlib.sha256(raw).hexdigest()==h.HASH
    assert hashlib.sha256(sel).hexdigest()=='e944f9b47bb7ed57677bf10b54c7a0ef3d51c50796c04f31a46a7ac827608d56'
    code=sel.decode()
    target='\t\t\t\tndistinct = get_variable_numdistinct(&vardata, &isdefault);\n'
    entry='void\nbtcostestimate(PlannerInfo *root,'
    assert code.count(target)==code.count(entry)==1
    head,body=code.split(entry)
    head=head.replace('#include "access/table.h"',p.c.root.INCLUDES+'#include "utils/guc.h"\n#include "access/table.h"',1)
    call=p.CALL[p.CALL.index('                if ((BLCKSZ'):p.CALL.index('                        Relation idx =')]
    call=call.replace('ndistinct > index->pages && indexSkipQuals == NIL &&','indexSkipQuals == NIL &&')
    call=call.replace('if ((BLCKSZ','if ('+modes(ARMS[3:])+' &&\n                    (BLCKSZ')
    body=body.replace(target,target+fmt('''
                /* Charge a complete, unparameterized two-column walk.
                 * Capture the leading NDV before adding the speculative
                 * element and before the stock cap on primitive scans. */
'''+call+PRICE))
    body=body.replace('\tCost\t\tdescentCost;', '\tCost\t\tdescentCost;\n\tCost\t\tlab_total = 0.0;',1)
    body=body.replace('\t*indexTotalCost = costs.indexTotalCost;', '''\t*indexTotalCost = costs.indexTotalCost;
\tif (lab_total > 0.0 && costs.indexSelectivity * index->tuples <= 1.5)
\t\t*indexTotalCost = Max(costs.indexStartupCost, lab_total);''',1)
    assert 'lab_total = 0' in body and 'lab_total);' in body and 'lab_total = total;' in body
    c=raw.decode()
    def sub(x,y):
        nonlocal c
        assert c.count(x)==1
        c=c.replace(x,fmt(y))
    marker='#include "utils/tuplesort.h"\n'
    sub(marker,marker+h.HEAD+'#include "utils/guc.h"\n')
    marker=c[c.rindex('/*',0,c.index('void\ncost_index(')):c.index('void\ncost_index(')]
    sub(marker,h.GATE+marker)
    cond=modes(ARMS[1:])
    index=h.INDEX[:h.INDEX.index('        Cost        cap')]+'''        double      tpages = baserel->pages;
        double      n = tuples_fetched;
        double      p = Min(tpages, ceil(2 * tpages * n / (2 * tpages + n)));

        if (strcmp(application_name, "lab_unit") == 0)
            run_cost += Min(io, n);
        else
            run_cost += 0.625 * n + p;
    }
    else
        run_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);'''
    bitmap=h.BITMAP[:h.BITMAP.index('        run_cost += Max')]+'''    {
        double      tpages = baserel->pages;
        double      n = tuples_fetched;
        double      p = Min(tpages, ceil(2 * tpages * n / (2 * tpages + n)));
        Cost        bound = 0.625 * n + p;

        if (strcmp(application_name, "lab_unit") == 0)
            bound = n;
        run_cost += Max(pages_fetched * cost_per_page, bound);
    }
    else
        run_cost += pages_fetched * cost_per_page;'''
    sub('\trun_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);',index.replace('LAB_ON',cond))
    sub('\trun_cost += pages_fetched * cost_per_page;',bitmap.replace('LAB_BM',cond))
    return m.diff(code,head+entry+body,'utils/adt/selfuncs.c')+m.diff(raw.decode(),c,'optimizer/path/costsize.c')+stride
