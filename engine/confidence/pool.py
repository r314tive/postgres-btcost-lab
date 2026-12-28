"""Make one isolated allocation-only control and one combined patch."""
from pathlib import Path
import difflib,subprocess,sys,tarfile,tempfile
from bounded import bt,head,base,change
batch='src/backend/access/index/batchscan.c'
def pool(files):
    files[head]=change(files[head],'} BTScanOpaqueData;', '''	MemoryContext lab_slab;
	Size		lab_item;
} BTScanOpaqueData;''')
    files[head]=change(files[head],'extern IndexScanDesc btbeginscan(','''extern char *bt_lab_allocate(IndexScanDesc scan, Size bytes);
extern IndexScanDesc btbeginscan(''')
    x=change(files[bt],'/*\n *\tbtbeginscan()', (base/'btpool.inc').read_text()+'\n/*\n *\tbtbeginscan()')
    x=change(x,'so->arrayContext = NULL;','so->arrayContext = NULL;\n\tso->lab_slab = NULL;\n\tso->lab_item = 0;')
    files[bt]=change(x,'\t/* so->arrayKeys and so->orderProcs are in arrayContext */','''	/* index_endscan has already released ring and cache via the table AM. */
	if (so->lab_slab != NULL)
	{
		Assert(scan->usebatchring);
		Assert(scan->nbatches_outstanding == 0);
		bt_lab_release(so);
	}
	/* so->arrayKeys and so->orderProcs are in arrayContext */''')
    x=change(files[batch],'#include "access/batchscan.h"','#include "access/batchscan.h"\n#include "access/nbtree.h"')
    files[batch]=change(x,'raw_batch_alloc = palloc(allocsz);','''if (scan->indexRelation->rd_indam->ambeginscan == btbeginscan)
			raw_batch_alloc = bt_lab_allocate(scan, allocsz);
		else
			raw_batch_alloc = palloc(allocsz);''')
def build(source,variant):
    parent={'kpool':'native','kplus':'kcache'}[variant]
    src=base/'patches'/(parent+'.patch')
    names=list(dict.fromkeys([s[6:] for s in src.read_text().splitlines() if s.startswith('--- a/')]+[head,bt,batch]))
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        origin={}
        with tarfile.open(source) as tar:
            for n in names:
                origin[n]=tar.extractfile(n).read().decode()
                (d/n).parent.mkdir(exist_ok=True,parents=True)
                (d/n).write_bytes(origin[n].encode())
        def apply(p):
            subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=nowarn',str(p)],cwd=d,check=True)
        if parent!='native':apply(src)
        files={n:(d/n).read_text(encoding='utf-8') for n in names}
        pool(files)
        out=base/'patches'/(variant+'.patch')
        blob=''.join(''.join(difflib.unified_diff(origin[n].splitlines(True),files[n].splitlines(True),'a/'+n,'b/'+n)) for n in names).encode()
        if out.exists() and out.read_bytes()!=blob:raise ValueError('existing variant changed')
        out.write_bytes(blob)
        for n in names:(d/n).write_bytes(origin[n].encode())
        apply(out)
        for n in names:
            if (d/n).read_bytes()!=files[n].encode():raise ValueError(n)
        print(variant,len(blob))
if __name__=='__main__':
    for name in ('kpool','kplus'):build(sys.argv[1],name)
