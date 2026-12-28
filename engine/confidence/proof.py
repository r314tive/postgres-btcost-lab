"""Challenge the false confidence observed when V contains several batches."""
from pathlib import Path
src=Path(__file__).parent
ex=(src/'leaseexec.c').read_text()
a=ex.index('		if (!use_v && s->vtids > 128)')
b=ex.index('#else',a)
ex=ex[:a]+'''		if (use_v)
		{
			IndexScanDesc scan = s->v->iss_ScanDesc;
			BatchRingItemPos *pos = &scan->batchringbuf.scanPos;
			IndexScanBatch first = tableam_index_batch(scan, pos->batch);

			/* Don't advance scanPos or discard the first batch. On success
			 * the AM certifies the end; otherwise abandon V altogether. */
			if (!first->knownEndForward &&
				(tableam_index_batch_full(scan) ||
				 tableam_index_fetch_next_batch(scan, ForwardScanDirection,
												first, pos) != NULL))
			{
				use_v = false;
				s->why = "extra V batch";
			}
		}
		if (!use_v)
			k_backoff(s);
''' + ex[b:]
(src/'proofexec.c').write_bytes(ex.encode())
build=(src/'lease.sh').read_text().replace('klease','kproof').replace('leaseexec.c','proofexec.c')
(src/'proof.sh').write_bytes(build.encode())
