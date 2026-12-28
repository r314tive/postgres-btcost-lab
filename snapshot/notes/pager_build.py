"""Lab only. Add resumable primitive scans and leaf continuations to a private scan.
No mutation of the server binary, catalog opclasses, AM callbacks or backend globals.
"""
from pathlib import Path
import hashlib
import slice_build as b
from slice_build import sub
SIG={'backend/access/nbtree/nbtsearch.c':'1293ed4581d686f1668eb13ff90a825c69b8ad197cea6370e4df350236651dda',
     'include/access/tableam_indexscan.h':'f2cf0fac4d61efce137f26a7dc90a2bcc5f17bc26be5056bc779f0de9fd59375',
     'backend/access/nbtree/nbtree.c':'b4ae7c1c23a1749395d5ff8337feeea04de9fc5f356d5d2011e13dc0f54ea7e7'}
FIELDS=r'''
    int pending; /* 0 ready, 1 resume with _bt_first, 2 resume at next leaf */
    BlockNumber leaf;
    BlockNumber previous;
    bool initial;
'''
LEAF=r'''
            Meter *m = (Meter *)scan->instrument;
            /* No page content lock. No matching entries in the scratch batch. */
            if (used_buffers()-m->start >= m->limit)
            {
                m->leaf = blkno;
                m->previous = lastcurrblkno;
                m->initial = firstpage;
                m->stopped = true;
                m->pending = 2;
                batchscan_release(scan, newbatch);
                return NULL;
            }
'''
BATCH=r'''
    Meter *m = (Meter *)scan->instrument;
    int resume = m->pending;

    if (scan->parallel_scan || dir != ForwardScanDirection ||
        !scan->usebatchring || scan->batchringbuf.markPos.valid)
        elog(ERROR, "serial forward lab scans only");
    m->pending = 0;
    for (;;)
    {
        if (resume == 2)
            batch = _bt_readnextpage(scan, m->leaf, m->previous, dir, m->initial);
        else if (resume == 1 || batch == NULL)
            batch = lab_first(scan,dir);
        else
            batch = lab_next(scan,dir,batch);
        if (m->stopped)
            return NULL;
        if (batch || !so->numArrayKeys)
            break;
        /* Same reset as the serial branch of _bt_start_prim_scan. */
        so->scanBehind = so->oppositeDirCheck = false;
        if (!so->needPrimScan)
            break;
        if (used_buffers()-m->start >= m->limit)
        {
            m->pending = 1;
            m->stopped = true;
            return NULL;
        }
        resume = 1;
    }
'''
RESUME=r'''if (((Meter *)scan->instrument)->pending)
    {
        /* scanPos already stepped past the old batch. Don't advance twice. */
        scanBatch = scanPos->valid ? tableam_index_batch(scan, scanPos->batch) : NULL;
        if (scanBatch && scanPos->item != scanBatch->lastItem+1)
            elog(ERROR, "invalid position for forward continuation");
    }
    else if (tableam_index_scanpos_advance(scan, direction, &scanBatch, scanPos))'''
def modify(h,funcs):
    def get(f):
        src=(h/'src/src'/f).read_bytes()
        assert hashlib.sha256(src).hexdigest()==SIG[f]
        return src.decode()
    s=get('backend/access/nbtree/nbtsearch.c')
    # Keep private static helpers, prefix nonstatic names to avoid interposition.
    s=sub(s,'/* read blkno, but check for interrupts first */',LEAF)
    s=s.replace('\n_bt_first(IndexScanDesc','\nlab_first(IndexScanDesc').replace('\n_bt_next(IndexScanDesc','\nlab_next(IndexScanDesc')
    for f in ('_bt_search','_bt_binsrch_insert','_bt_compare','_bt_get_endpoint'):
        s=s.replace('\n'+f+'(','\nlab'+f+'(')
    bt=get('backend/access/nbtree/nbtree.c')
    bt=bt[bt.index('IndexScanBatch\nbtgetbatch('):]
    bt=bt[:bt.index('\n}')+2]
    bt=bt.replace('IndexScanBatch\nbtgetbatch(','static IndexScanBatch\nlab_getbatch(')
    bt=bt[:bt.index('/* Each loop iteration performs another primitive index scan */')]+BATCH+bt[bt.index('\n\t/*\n\t * When the just-read page'):]
    core=get('include/access/tableam_indexscan.h')
    core=core[core.index('static pg_always_inline IndexScanBatch\ntableam_index_fetch_next_batch('):]
    core=core[:core.index('\n}')+2].replace('tableam_index_fetch_next_batch(','lab_fetch(')
    start=core.index('batch = scan->indexRelation->rd_indam->amgetbatch')
    end=core.index('if (!batch)',start)
    core=core[:start]+'''batch = lab_getbatch(scan,priorBatch,direction);
    if (((Meter *)scan->instrument)->stopped)
        return NULL; /* PAUSED, not EOF. Do not mark priorBatch as terminal. */
    '''+core[end:]
    funcs=sub(funcs,'if (tableam_index_scanpos_advance(scan, direction, &scanBatch, scanPos))',RESUME)
    funcs=sub(funcs,'scanBatch = tableam_index_fetch_next_batch(','scanBatch = lab_fetch(')
    return '\n'.join([s,bt,core,funcs])
def build(block):
    src=Path(b.__file__).read_text()
    src=sub(src,'return sub(funcs,loc,loc+', 'return modify(Path.home()/f"b{block}",sub(funcs,loc,loc+')
    src=sub(src,"m->tids++;')","m->tids++;'))")
    src=src.replace('bt_slice','bt_page').replace('bt_log','bt_plog')
    env={'__name__':'lab','modify':modify}
    exec(src,env)
    env['fields']+=FIELDS
    env['record']=sub(env['record'],'%d,%ld]"','%d,%ld,%d]"')
    env['record']=sub(env['record'],'(long)count[j]);','(long)count[j],s->pending);')
    env['build'](block)
if __name__=='__main__':
    for n in (8,32):build(n)
