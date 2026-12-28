"""Frozen diagnostic price on both sides of the choice; heap cap in
TIDs learned in previous experiments. Compare identical units with
and without a root read; never change the executor.
"""
import hashlib
if __package__:from . import separator_cost as sc, heap_cost as h
else:import separator_cost as sc,heap_cost as h
NAMES=['btsepunit','btseptid']
def patch(raw,original,op,v):
    assert v in NAMES and hashlib.sha256(op).hexdigest()==h.HASH
    part=sc.patch(raw,original,sc.NAMES[NAMES.index(v)])
    code=sc.gen.apply(raw,part.decode())
    i=code.index('double\t  descent = ',code.index('int\t\t cut ='))
    j=code.index('double\t  linear',i)
    code=code[:i]+code[j:]
    i=code.index('lab_total = random_page_cost * leaves')
    j=code.index(';',i)
    code=code[:i]+'''lab_total = (BLCKSZ == 8192 ? 4.25 : 5.25) * leaves +
                                        0.04 * linear'''.replace('    ','\t')+code[j:]
    s=op.decode()
    c=s
    def sub(x,y):
        nonlocal c
        assert c.count(x)==1
        c=c.replace(x,y.replace('    ','\t'))
    marker='#include "utils/tuplesort.h"\n'
    sub(marker,marker+h.HEAD)
    marker=c[c.rindex('/*',0,c.index('void\ncost_index(')):c.index('void\ncost_index(')]
    sub(marker,h.GATE+marker)
    cond='superuser() && (BLCKSZ == 8192 || BLCKSZ == 32768)'
    idx=h.INDEX.replace('LAB_ON',cond).replace('LAB_ORDER','').replace('LAB_RATE','spc_seq_page_cost')
    bmp=h.BITMAP.replace('LAB_BM',cond).replace('LAB_RATE','spc_seq_page_cost')
    sub('\trun_cost += max_IO_cost + csquared * (min_IO_cost - max_IO_cost);',idx)
    sub('\trun_cost += pages_fetched * cost_per_page;',bmp)
    return sc.gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')+sc.gen.hc.diff(s,c,'optimizer/path/costsize.c')
def price(b,m,s,l):
    return (4.25 if b==8 else 5.25)*m+.04*max(0,m-s-1)*l+4.0125
