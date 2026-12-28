"""Generate the three research diffs against PostgreSQL 9a96fa1fb5bb plus project.patch."""
import argparse
from difflib import unified_diff
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BT = "src/backend/access/nbtree/nbtree.c"
READ = "src/backend/access/nbtree/nbtreadpage.c"
HEAP = "src/backend/access/heap/heapam_indexscan.c"
COST = "src/backend/utils/adt/selfuncs.c"
TRACE_HEADER = r'''
#include "utils/guc.h"
#include "access/transam.h"

/* Extra scan-local storage only in the diagnostic build. */
typedef struct LabTrace
{
    int leaves, candidates, skipped, attempts, dead, maxdead, marked, covered, writes;
} LabTrace;
#define LABTRACE(so) ((LabTrace *) ((char *) (so) + MAXALIGN(sizeof(BTScanOpaqueData))))
'''
EMIT = r'''
    if (RelationGetRelid(scan->indexRelation) >= FirstNormalObjectId &&
        application_name && strcmp(application_name, "btprobe") == 0)
    {
        LabTrace *t = LABTRACE(so);

        elog(NOTICE, "LABBT %s %d %d %d %d %d %d %d %d %d",
             RelationGetRelationName(scan->indexRelation),
             t->leaves, t->candidates, t->skipped, t->attempts, t->dead, t->maxdead,
             t->marked, t->covered, t->writes);
    }
'''
HEAP_EMIT = r'''
    if (RelationGetRelid(scan->indexRelation) >= FirstNormalObjectId &&
        application_name && strcmp(application_name, "btprobe") == 0)
        elog(NOTICE, "LABHEAP %s %u", RelationGetRelationName(scan->indexRelation),
             (unsigned) hscan->xs_blkswitch_count);
'''


def once(text, anchor, substitution):
    if text.count(anchor) != 1:
        raise ValueError(f"source mismatch {anchor!r}")
    return text.replace(anchor, substitution)


def after(text, anchor, insert):
    return once(text, anchor, anchor+insert)


def before(text, anchor, insert):
    return once(text, anchor, insert+anchor)


def trace(source):
    bt = after(source[BT], '#include "utils/wait_event.h"\n', TRACE_HEADER)
    bt = once(bt, 'so = palloc_object(BTScanOpaqueData);',
              'so = palloc(MAXALIGN(sizeof(BTScanOpaqueData)) + sizeof(LabTrace));\n'
              '\tMemSet(LABTRACE(so), 0, sizeof(LabTrace));')
    bt = before(bt, "\t/*\n\t * Reset the scan keys", "\tMemSet(LABTRACE(so), 0, sizeof(LabTrace));\n")
    bt = after(bt, "\tAssert(batch->numDead > 0);\n", r'''
    LABTRACE(scan->opaque)->attempts++;
    LABTRACE(scan->opaque)->dead += batch->numDead;
    LABTRACE(scan->opaque)->maxdead = Max(LABTRACE(scan->opaque)->maxdead, batch->numDead);
''')
    bt = after(bt, "\t\t\tItemIdMarkDead(iid);\n", r'''            LABTRACE(scan->opaque)->marked++;
            LABTRACE(scan->opaque)->covered += BTreeTupleIsPosting(ituple)
                ? BTreeTupleGetNPosting(ituple) : 1;
''')
    bt = after(bt, "\t\tBufferFinishSetHintBits(buf, true, true);\n",
               "\t\tLABTRACE(scan->opaque)->writes++;\n")
    bt = before(bt, "\t/* Release storage */\n\tif (so->keyData", EMIT)
    read = after(source[READ], '#include "utils/rel.h"\n', TRACE_HEADER)
    read = before(read, "\t/* save the page/buffer block number", "\tLABTRACE(so)->leaves++;\n")
    read = after(read, "if (ignore_killed_tuples && ItemIdIsDead(iid))\n\t\t\t{\n\t\t\t\toffnum = OffsetNumberNext(offnum);",
                 "\n\t\t\t\tLABTRACE(so)->skipped++;")
    read = before(read, "\treturn (newbatch->firstItem <= newbatch->lastItem);",
                  "\tLABTRACE(so)->candidates += Max(0, newbatch->lastItem - newbatch->firstItem + 1);\n")
    heap = after(source[HEAP], '#include "storage/predicate.h"\n',
                 '#include "utils/guc.h"\n#include "access/transam.h"\n')
    heap = before(heap, "\t/* drop pin if there's a pinned heap page */", HEAP_EMIT)
    return {BT:bt, READ:read, HEAP:heap}


def pulse(source):
    """Minimum comparator. One backend-local index identifier. No key provenance."""
    bt = after(source[BT], '#include "utils/wait_event.h"\n', r'''
#include "access/transam.h"

/* Experimental feedback. One backend only. No relation or tuple pointers. */
extern bool lab_recent_mark(Oid indexid);
static Oid lab_marked;

bool
lab_recent_mark(Oid indexid)
{
    return lab_marked == indexid;
}
''')
    bt = before(bt, "\t/* get the scan */\n\tscan = RelationGetIndexScan", r'''    if (OidIsValid(lab_marked) && RelationGetRelid(rel) >= FirstNormalObjectId)
        lab_marked = InvalidOid;
''')
    bt = after(bt, "\t\tBufferFinishSetHintBits(buf, true, true);\n", r'''        if (RelationGetRelid(rel) >= FirstNormalObjectId && rel->rd_index->indisunique)
            lab_marked = RelationGetRelid(rel);
''')
    cost = after(source[COST], '#include "utils/pgstat_internal.h"\n',
                 '\nextern bool lab_recent_mark(Oid indexid);\n')
    cost = before(cost, "\t\t\t\t\tpages = ceil(dead / Max(1.0, density));", r'''                    /* Upper test of one-bit feedback. Only discounts heap work. */
                    if (index->nkeycolumns == 1 && lab_recent_mark(index->indexoid))
                        dead = 0;
''')
    return {BT:bt,COST:cost}


def render(source, generate):
    body = []
    for path,modified in sorted(generate(source).items()):
        body.extend(unified_diff(source[path].splitlines(True),modified.splitlines(True),
                                 "a/"+path,"b/"+path))
    return "".join(re.sub(r"^\+((?:    )+)", lambda m:"+"+"\t"*(len(m[1])//4), line)
                   for line in body).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree",type=Path,help="Postgres source tree with snapshot/project.patch applied")
    parser.add_argument("out",type=Path)
    opt = parser.parse_args()
    source = {k:(opt.tree/k).read_text(encoding="utf-8") for k in (BT,READ,HEAP,COST)}
    opt.out.mkdir(exist_ok=True,parents=True)
    from guard import guard
    for create in (trace,pulse,guard):
        blob = render(source,create)
        target = opt.out/(create.__name__+".patch")
        if target.exists() and target.read_bytes()!=blob:
            raise ValueError(f"existing diff changed: {target.name}")
        target.write_bytes(blob)
        print(target,len(blob))


if __name__=="__main__":
    main()
