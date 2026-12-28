"""Independent accounting of timed calls and boundaries, not a pooled speedup."""
import csv,math
from collections import defaultdict
from evidence import require

def add(store,stage,cat):
    def entry(method,blocks,calls,total):
        require(blocks>0 and calls>=blocks and total>0 and math.isfinite(total),(stage,method))
        item=store.setdefault((stage,method),[0,0,0,0.])
        item[0]+=1
        item[1]+=blocks
        item[2]+=calls
        item[3]+=total
    for name in ('bench','life','cross','stream','txmix'):
        if name not in cat:continue
        v=cat[name]
        r=v['batches']
        n=v['n']
        entry(name,len(r),len(r)*n,n*sum(float(x['us']) for x in r))
    if 'wire' in cat:
        v=cat['wire']
        n=v['n']
        for t in v['tests']:
            r=t['batches']
            entry('wire_'+t['mode'],len(r),len(r)*n,n*sum(x[3] for x in r))
    for name in ('phases','perf'):
        if name not in cat:continue
        v=cat[name]
        n=v['n']
        r=v['batches']
        entry(name,len(r),len(r)*n,n*sum(x[3] for x in r))
    if 'horizon' in cat:
        r=cat['horizon']['batches']
        entry('horizon',len(r),sum(x[2] for x in r),sum(x[5]+x[6]+x[7] for x in r))

def write(out,store):
    with (out/'timed-calls.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['stage','timer','clusters','blocks','timed_calls','timed_seconds'])
        for key,(clusters,n,calls,total) in sorted(store.items()):
            writer.writerow([*key,clusters,n,calls,round(total/1e6,6)])
