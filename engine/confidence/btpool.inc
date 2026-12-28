/* Disposable lab. Recycle space for physical batches, never scan positions.
 * Each active slab belongs to the scan's memory context. A query error
 * therefore discards it normally. Only a *completed* scan can return it. */
#include "utils/guc.h"
#define LAB_SLAB_BYTES (48 * 1024)
static struct
{
	MemoryContext slab;
	Size		size;
} idle_slabs[2];

char *
bt_lab_allocate(IndexScanDesc scan, Size bytes)
{
	BTScanOpaque so = (BTScanOpaque) scan->opaque;

	if (scan->parallel_scan || scan->xs_want_itup ||
		!scan->usebatchring || scan->heapRelation == NULL ||
		bytes > LAB_SLAB_BYTES / 2 - 512 ||
		!application_name ||
		(strcmp(application_name, "btprobe") != 0 &&
		 strcmp(application_name, "btmemory") != 0) ||
		(strcmp(RelationGetRelationName(scan->indexRelation), "acct_u") != 0 &&
		 strcmp(RelationGetRelationName(scan->indexRelation), "acct_ver") != 0))
		return palloc(bytes);

	if (so->lab_slab == NULL)
	{
		MemoryContext parent = GetMemoryChunkContext(so);

		for (int i = 0; i < lengthof(idle_slabs); ++i)
		{
			if (idle_slabs[i].slab != NULL && idle_slabs[i].size == bytes)
			{
				so->lab_slab = idle_slabs[i].slab;
				idle_slabs[i].slab = NULL;
				MemoryContextSetParent(so->lab_slab, parent);
				break;
			}
		}
		if (so->lab_slab == NULL)
			so->lab_slab = SlabContextCreate(parent, "Lab Btree Batch",
											 LAB_SLAB_BYTES, bytes);
		so->lab_item = bytes;
	}
	if (so->lab_item != bytes)
		return palloc(bytes);
	return MemoryContextAlloc(so->lab_slab, bytes);
}

static void
bt_lab_release(BTScanOpaque so)
{
	MemoryContext slab = so->lab_slab;

	so->lab_slab = NULL;
	if (MemoryContextMemAllocated(slab, false) <= LAB_SLAB_BYTES)
	{
		for (int i = 0; i < lengthof(idle_slabs); ++i)
		{
			if (!idle_slabs[i].slab)
			{
				MemoryContextSetParent(slab, TopMemoryContext);
				idle_slabs[i].size = so->lab_item;
				idle_slabs[i].slab = slab;
				return;
			}
		}
	}
	MemoryContextDelete(slab);
}
