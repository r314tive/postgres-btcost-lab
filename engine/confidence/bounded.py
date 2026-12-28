"""Construct independent PostgreSQL patches on top of the measured kauto source."""
from pathlib import Path
import difflib, subprocess, sys, tarfile, tempfile
base=Path(__file__).resolve().parent
head='src/include/access/nbtree.h'
bt='src/backend/access/nbtree/nbtree.c'
search='src/backend/access/nbtree/nbtsearch.c'
ex='src/backend/executor/nodeIndexscan.c'
def change(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError((a,n,s.count(a)))
    return s.replace(a,b)
def cap(files):
    h=change(files[head],'} BTScanOpaqueData;', '''	int			lab_steps;	/* disabled, remaining plus one, or cancelled */
} BTScanOpaqueData;''')
    h=change(h,'typedef BTScanOpaqueData *BTScanOpaque;','typedef BTScanOpaqueData *BTScanOpaque;\n\n'+(base/'btstep.inc').read_text())
    files[head]=h
    b=change(files[bt],'so = palloc_object(BTScanOpaqueData);','so = palloc_object(BTScanOpaqueData);\n\tso->lab_steps = 0;')
    b=change(b,'so->numberOfKeys = 0;		/* until _bt_preprocess_keys sets it */','so->lab_steps = 0;\n\tso->numberOfKeys = 0;		/* until _bt_preprocess_keys sets it */')
    b=change(b,'''		if (batch == NULL)
			batch = _bt_first(scan, dir);
		else
			batch = _bt_next(scan, dir, batch);''','''		if (batch == NULL)
		{
			if (bt_lab_stop(so))
			{
				Assert(scan->usebatchring && !scan->parallel_scan);
				return NULL;
			}
			batch = _bt_first(scan, dir);
		}
		else
			batch = _bt_next(scan, dir, batch);

		if (unlikely(so->lab_steps < 0))
		{
			Assert(batch == NULL);
			return NULL;
		}''')
    files[bt]=b
    files[search]=change(files[search],'''			/* read blkno, but check for interrupts first */''','''			/* No buffer locked or pinned for newbatch at this point. */
			if (bt_lab_stop((BTScanOpaque) scan->opaque))
			{
				Assert(scan->usebatchring && !scan->parallel_scan);
				batchscan_release(scan, newbatch);
				return NULL;
			}
			/* read blkno, but check for interrupts first */''')
    s=change(files[ex],'/* Experimental serial point scans. This lives in nodeIndexscan.c. */',
             '#include "access/nbtree.h"\n/* Experimental serial point scans. This lives in nodeIndexscan.c. */')
    s=change(s,'\tpos = &scan->batchringbuf.scanPos;', '''	if (node == s->v)
	{
		/* Four primitive starts or lateral steps for the entire probe.
		 * Only the alternate can be cancelled. No rows delivered yet. */
		Assert(!scan->parallel_scan && scan->usebatchring);
		((BTScanOpaque) scan->opaque)->lab_steps = 5;
	}
	pos = &scan->batchringbuf.scanPos;''')
    s=change(s,'''\tif (use_v)
	{
		index_endscan(s->u->iss_ScanDesc);''','''	/* A cancelled scan is never a certificate of exhaustion. In
	 * particular, NULL from amgetbatch may have marked a prior batch as
	 * the last one. Destroy that complete V descriptor and continue U. */
	if (s->v && s->v->iss_ScanDesc)
	{
		BTScanOpaque so = (BTScanOpaque) s->v->iss_ScanDesc->opaque;

		if (so->lab_steps < 0)
		{
			use_v = false;
			s->why = "V work limit";
			k_backoff(s);
		}
		if (use_v)
			so->lab_steps = 0;
	}
	if (use_v)
	{
		index_endscan(s->u->iss_ScanDesc);''')
    files[ex]=s

def build(source,variant):
    parent=base/'patches/kauto.patch'
    names=[l[6:] for l in parent.read_text().splitlines() if l.startswith('--- a/')]+[head,bt,search]
    if variant in ('kmap','kmapcap'):
        import leaftrace
        names.append(leaftrace.readpage)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        original={}
        with tarfile.open(source) as tar:
            for n in names:
                original[n]=tar.extractfile(n).read().decode()
                (d/n).parent.mkdir(exist_ok=True,parents=True)
                (d/n).write_bytes(original[n].encode())
        subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=nowarn',str(parent)],cwd=d,check=True)
        files={n:(d/n).read_text(encoding='utf-8') for n in names}
        cap(files)
        if variant in ('kcache','ksmall','kline'):
            files[ex]=change(files[ex],(base/'lease.inc').read_text().rstrip(),(base/'four.inc').read_text().rstrip())
            if variant!='kcache':
                label='simple.h' if variant=='ksmall' else 'linear.h'
                files[ex]=change(files[ex],(base/'model.h').read_text(),(base/label).read_text())
        elif variant in ('kmap','kmapcap'):
            leaftrace.instrument(files,variant=='kmapcap')
        elif variant!='kbound':raise ValueError(variant)
        out=base/'patches'/(variant+'.patch')
        blob=''.join(''.join(difflib.unified_diff(original[n].splitlines(True),files[n].splitlines(True),'a/'+n,'b/'+n)) for n in names).encode()
        if out.exists() and out.read_bytes()!=blob:raise ValueError('existing variant changed')
        out.write_bytes(blob)
        for n in names:(d/n).write_bytes(original[n].encode())
        subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=nowarn',str(out)],cwd=d,check=True)
        for n in names:
            content=(d/n).read_bytes()
            if content!=files[n].encode():
                print(n,len(content),len(files[n].encode()),content.count(bytes([13])))
                raise ValueError(n)
        print(variant,len(blob))
if __name__=='__main__':build(sys.argv[1],sys.argv[2])
