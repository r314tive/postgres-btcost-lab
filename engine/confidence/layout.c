/* Extracted by layout.py from kcache.patch and kbound.patch. */
#include "postgres.h"
#include "access/nbtree.h"
#include "access/relscan.h"
#include "nodes/execnodes.h"
#include "utils/memutils.h"
#undef printf
typedef struct LabDispatch
{
	CustomScanState css;
	IndexScanState *u;
	IndexScanState *v;
	IndexScanState *chosen;
	int			flags;
	int			tids;
	bool        veto;
    Oid         candidate_oid;
    int32       candidate_ver;
    IndexScanInstrumentation counter;
    int         vtids;
    int         confidence;
    const char *why;
    int64 span;
	int64		probe_b;
	int64		setup_b;
	bool        empty;
} LabDispatch;
typedef struct Single
{
	MemoryContextCallback cleanup;
	Oid u;
	Oid v;
	int32 ver;
	int len;
	char code[96];
	TransactionId xmin;
	TransactionId xmax;
	CommandId cid;
	uint64 completions;
	int left;
} Single;
typedef struct KLease
{
	Oid			u;
	Oid			v;
	int32		ver;
	int			len;
	char		code[96];
	TransactionId xmin;
	TransactionId xmax;
	CommandId	cid;
	uint64		completions;
	int			left;
} KLease;
typedef struct KSlots
{
	MemoryContextCallback cleanup;
	unsigned	cursor;
	KLease		items[4];
} KSlots;
static struct {
    Oid oid;
    int32 ver;
    int remaining;
} k_negative;
int main(void)
{
    size_t maxitems=MaxTIDsPerBTreePage;
    size_t hdr=offsetof(IndexScanBatchData,items);
    size_t opaque=MAXALIGN(sizeof(BTBatchData));
    size_t item=sizeof(BatchMatchingItem);
    size_t bytes=opaque+MAXALIGN(hdr+maxitems*item);
    printf("{\"block\":%d,\"maxitems\":%zu,\"base\":%zu,\"bt\":%zu,\"item\":%zu,"
           "\"plain_batch\":%zu,\"single\":%zu,\"four\":%zu,\"entry\":%zu,"
           "\"negative\":%zu,\"wrapper\":%zu,\"custom\":%zu,\"ptr\":%zu,\"scan\":%zu}\n",
           BLCKSZ,maxitems,hdr,opaque,item,bytes,sizeof(Single),sizeof(KSlots),
           sizeof(KLease),sizeof(k_negative),sizeof(LabDispatch),sizeof(CustomScanState),
           sizeof(void *),sizeof(BTScanOpaqueData));
    return 0;
}
