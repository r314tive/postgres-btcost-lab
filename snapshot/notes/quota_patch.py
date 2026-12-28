"""Create the optional scoped B-tree quota patch from pristine PG 9a96fa1fb5bb sources."""
import hashlib,difflib
from pathlib import Path
HASH={'nbtpage.c':'c811bfe8db7300058f85fc1e7b21880a3c71fee62d3681b33f6b13432feda956',
      'nbtsearch.c':'1293ed4581d686f1668eb13ff90a825c69b8ad197cea6370e4df350236651dda',
      'nbtree.c':'b4ae7c1c23a1749395d5ff8337feeea04de9fc5f356d5d2011e13dc0f54ea7e7'}
API=r'''
/*
 * Single-backend laboratory instrumentation, only for the forward probe.
 * q = {limit, ReadBuffer calls, strict, stopped, primitive scans, steps,
 *      returned batches, generated items, metapage reads}.
 * A zero limit is for measurement only. The caller must disarm on ERROR.
 */
#include "access/relscan.h"
PGDLLEXPORT void bt_lab_setquota(IndexScanDesc scan, int *q);
extern bool bt_lab_boundary(IndexScanDesc scan, int at);
extern void bt_lab_items(IndexScanDesc scan, int n);
static IndexScanDesc quota_scan;
static int *quota_state;

void
bt_lab_setquota(IndexScanDesc scan, int *q)
{
    if (scan && quota_scan)
        elog(ERROR, "nested quota probe");
    quota_scan = scan;
    quota_state = q;
}

bool
bt_lab_boundary(IndexScanDesc scan, int at)
{
    if (scan == quota_scan)
    {
        if (!quota_state[2] && quota_state[0] && quota_state[1] >= quota_state[0])
        {
            quota_state[3] = 1;
            return true;
        }
        if (at)
            quota_state[at]++;
    }
    return false;
}

void
bt_lab_items(IndexScanDesc scan, int n)
{
    if (scan == quota_scan)
    {
        quota_state[6]++;
        quota_state[7] += n;
    }
}

static inline Buffer
lab_readbuf(Relation rel, BlockNumber blkno, int access)
{
    if (unlikely(quota_scan != NULL && access == BT_READ &&
                 rel == quota_scan->indexRelation))
    {
        if (quota_state[2] && quota_state[0] && quota_state[1] >= quota_state[0])
        {
            quota_state[3] = 1;
            ereport(ERROR, (errcode(MAKE_SQLSTATE('P','Z','7','2','1')),
                            errmsg_internal("laboratory B-tree observation budget")));
        }
        quota_state[1]++;
        if (blkno == BTREE_METAPAGE)
            quota_state[8]++;
    }
    return ReadBuffer(rel, blkno);
}
'''
def modify(name,s):
    if name=='nbtpage.c':
        start=s.index('Buffer\n_bt_getbuf(');stop=s.index('Buffer\n_bt_allocbuf(')
        k=s.index('Buffer\n_bt_relandgetbuf(')
        src='buf = ReadBuffer(rel, blkno);'
        dst='buf = lab_readbuf(rel, blkno, access);'
        code=s[:start]+s[start:stop].replace(src,dst)+s[stop:k]+s[k:].replace(src,dst,2)
        assert code.count(dst)==3
        return code.replace('static BTMetaPageData *_bt_getmeta',API+'\nstatic BTMetaPageData *_bt_getmeta',1)
    decl='\nextern bool bt_lab_boundary(IndexScanDesc scan, int at);\n'
    if name=='nbtree.c':
        k=s.index('IndexScanBatch\nbtgetbatch(')
        header='#include "utils/wait_event.h"\n'
        s=s[:k].replace(header,header+decl+'extern void bt_lab_items(IndexScanDesc scan, int n);\n')+s[k:]
        k=s.index('IndexScanBatch\nbtgetbatch(')
        src='\t\tif (batch == NULL)\n\t\t\tbatch = _bt_first(scan, dir);'
        dst='\t\tif (bt_lab_boundary(scan, batch ? 0 : 4))\n\t\t\treturn NULL;\n'+src
        s=s[:k]+s[k:].replace(src,dst,1)
        src='BTBatchData *btbatch = BTBatchGetData(scan, batch);'
        return s[:k]+s[k:].replace(src,src+'\n\n\t\tbt_lab_items(scan, batch->lastItem - batch->firstItem + 1);',1)
    header='#include "utils/rel.h"\n'
    s=s.replace(header,header+decl,1)
    src='\t\t\tbtnewbatch->buf = _bt_getbuf(rel, blkno, BT_READ);'
    dst='''\t\t\tif (bt_lab_boundary(scan, 5))
\t\t\t{
\t\t\t\tbatchscan_release(scan, newbatch);
\t\t\t\treturn NULL;
\t\t\t}
'''+src
    return s.replace(src,dst,1)
def patch(get):
    out=''
    for name,digest in HASH.items():
        raw=get(name);assert hashlib.sha256(raw).hexdigest()==digest
        s=raw.decode()
        v=modify(name,s)
        assert 'bt_lab_boundary' in v and v!=s
        path='src/backend/access/nbtree/'+name
        out+=''.join(difflib.unified_diff(s.splitlines(True),v.splitlines(True),'a/'+path,'b/'+path))
    assert 'bt_lab_items(scan, batch->lastItem' in out and 'bt_lab_boundary(scan, batch ? 0 : 4)' in out
    return out.encode()
if __name__=='__main__':
    import sys
    root=Path(sys.argv[1])/'src/backend/access/nbtree'
    sys.stdout.buffer.write(patch(lambda name:(root/name).read_bytes()))
