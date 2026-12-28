"""Static single-function treatment of external parameters and constants."""
import re
if __package__:from . import heap_generation as gen
else:import heap_generation as gen
MATCH=r'''                    if ((IsA(arg, Const) && ((Const *) arg)->consttype == INT8OID &&
                         !((Const *) arg)->constisnull) ||
                        (IsA(arg, Param) && ((Param *) arg)->paramkind == PARAM_EXTERN &&
                         ((Param *) arg)->paramtype == INT8OID))
'''
def change(src,left,right,text):
    i=src.index(left)
    j=src.index(right,i)
    return src[:i]+text.replace('    ','\t')+src[j:]
def match(raw,base):
    code=gen.apply(raw,base.decode())
    code=change(code,'\t\t\t\t\tif (IsA(arg, Const)','\t\t\t\t\t{\n',MATCH)
    return gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')
VISITS=r'''                            double      leaves = pages - 2.0;
                            double      visits = Min(leaves, k + 1.0);
                            double      rho = k / leaves;
                            double      lambda = (visits - 1.0) * k / n;
                            double      rate = (1.0 - Min(1.0, rho) * lambda /
                                                (2.0 + lambda)) *
                                               Min(1.0, Max(0.0, 3.0 - rho));
                            double      searches = 1.0 + (visits - 1.0) * rate;
                            double      linear = n * (1.0 - rate);
                            double      descent = cpu_operator_cost *
                                (ceil(log(n) / log(2.0)) +
                                 (index->tree_height + 1) * DEFAULT_PAGE_CPU_MULTIPLIER);

                            /* Lab model for a single internal level. Approximate
                             * the tail of a forced right walk in balanced runs. */
                            lab_total = random_page_cost * visits + descent * searches +
                                (cpu_index_tuple_cost + cpu_operator_cost) * linear;
'''
def visits(raw,base):
    code=gen.apply(raw,base.decode())
    code=code.replace('if (n > 1 && k > 0)','if (n > 1 && k > 0 && index->tree_height == 1)')
    i=code.index('if (n > 1 && k > 0 && index->tree_height == 1)')
    start=code.index('\n',code.index('{',i))+1
    end=code.index('\t\t\t\t\t\t}\n',start)
    code=code[:start]+VISITS.replace('    ','\t')+code[end:]
    return gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')
