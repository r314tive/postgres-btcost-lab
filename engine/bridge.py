"""Generate bridge.patch from frozen project.patch. Python >= 3.9, no Git.

python3 -B bridge.py /path/to/snapshot/project.patch new/bridge.patch
Output must be new. Apply only to pristine PostgreSQL 9a96fa1fb5bb.
"""
import argparse
import hashlib
from pathlib import Path
import re


PROJECT = "56c70ba0f8e24743a189c47f7f9ab36afda309994cdc2744466624788b190e5a"
HUNK = re.compile(r"^@@ -(\d+),(\d+) \+(\d+),(\d+) @@(.*)$")

HELPER = """/*
 * bridge: steady-state experiment for a plain unique text probe.
 * A short visibility horizon may let an earlier plain scan mark old
 * entries dead. Discount the stress scenarios only if one leaf could
 * plausibly contain a compact posting representation of the churn.
 * Neither packing nor kill hints are guaranteed. A first probe may
 * have to visit the whole heap chain, and bitmap scans do not kill.
 */
static bool
btcost_bridge(Relation heap, IndexPath *path, const PgStat_StatTabEntry *stats)
{
	IndexOptInfo *index = path->indexinfo;
	IndexClause *ic;
	RestrictInfo *ri;
	Snapshot	snap;
	PgStat_RelationStatus *pending;
	Relation	idx;
	bool		dedup;
	int32		width;
	int			keybytes;
	int			perlist;
	double		updates;
	double		tids;
	double		postings;
	double		bytes;

	/* Caller checked unique, immediate, complete, real point search. */
	if (path->path.pathtype != T_IndexScan || path->path.param_info != NULL ||
		path->path.parallel_aware || path->path.parallel_workers != 0 ||
		index->ncolumns != 1 || index->nkeycolumns != 1 ||
		index->indexkeys[0] <= 0 || index->indexprs != NIL ||
		index->opcintype[0] != TEXTOID || index->opfamily[0] != TEXT_BTREE_FAM_OID ||
		!OidIsValid(index->indexcollations[0]) ||
		list_length(path->indexclauses) != 1 || !ActiveSnapshotSet())
		return false;
	ic = linitial_node(IndexClause, path->indexclauses);
	if (ic->lossy || ic->indexcol != 0 || list_length(ic->indexquals) != 1)
		return false;
	ri = linitial_node(RestrictInfo, ic->indexquals);
	if (!IsA(ri->clause, OpExpr) ||
		((OpExpr *) ri->clause)->opno != TextEqualOperator)
		return false;

	snap = GetActiveSnapshot();
	if (snap->snapshot_type != SNAPSHOT_MVCC || snap->takenDuringRecovery ||
		!TransactionIdIsNormal(snap->xmax) ||
		!TransactionIdEquals(snap->xmin, snap->xmax))
		return false;

	/*
	 * Non-HOT event counts since reset, including unflushed local events.
	 * Do not add a pending dead-tuple delta to an ANALYZE estimate.
	 * Other backends' pending counts are invisible to this experiment.
	 */
	updates = (double) stats->tuples_updated - stats->tuples_hot_updated;
	pending = find_relstat_entry_kind(PGSTAT_KIND_RELATION, RelationGetRelid(heap));
	if (pending)
	{
		bool		reset = pending->tab.truncdropped;

		updates += (double) pending->tab.counts_xact.tuples_updated -
			pending->tab.counts_xact.tuples_hot_updated;
		pfree(pending);
		if (reset)
			return false;
	}
	tids = 1.0 + updates;
	if (updates <= 0.0 || tids * sizeof(ItemPointerData) > BLCKSZ)
		return false;

	/*
	 * Approximate the regular dedup pass's size limit. Charge one key
	 * and line pointer per posting list, alignment slack and a high key.
	 * The single-value strategy, neighboring keys and splits can all
	 * make real packing worse. No index pages are read to verify it.
	 */
	width = get_attavgwidth(RelationGetRelid(heap), index->indexkeys[0]);
	if (width <= 0 || width >= (int) BTMaxItemSize / 2)
		return false;
	keybytes = MAXALIGN(sizeof(IndexTupleData) + width);
	perlist = ((int) MAXALIGN_DOWN(Min(BTMaxItemSize / 2, INDEX_SIZE_MASK))
			   - keybytes) / (int) sizeof(ItemPointerData);
	if (perlist < 2)
		return false;
	postings = ceil(tids / perlist);
	bytes = SizeOfPageHeaderData + MAXALIGN(sizeof(BTPageOpaqueData))
		+ keybytes + MAXALIGN(sizeof(ItemPointerData)) + sizeof(ItemIdData)
		+ tids * sizeof(ItemPointerData)
		+ postings * (keybytes + sizeof(ItemIdData) + MAXIMUM_ALIGNOF - 1);
	if (bytes > BLCKSZ ||
		!get_collation_isdeterministic(index->indexcollations[0]))
		return false;

	/* The planner already holds an index lock. No metapage check here. */
	idx = index_open(index->indexoid, NoLock);
	dedup = BTGetDeduplicateItems(idx);
	index_close(idx, NoLock);
	if (!dedup)
		return false;

	/*
	 * xmin == xmax alone misses older read-only snapshots and slots.
	 * This exact horizon check scans the process array. Lab only.
	 */
	return TransactionIdPrecedesOrEquals(snap->xmax,
										 GetOldestNonRemovableTransactionId(heap));
}

"""

CALL = """
				if ((pressure > 1.0 || *heap_work > 0.0) &&
					btcost_bridge(heap, path, &local))
				{
					pressure = 1.0;
					*heap_work = 0.0;
				}
"""


def additions(s):
    return "".join("+" + line + "\n" for line in s.splitlines())


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"anchor mismatch: {old!r}")
    return text.replace(old, new)


def recount(text):
    """Retain old ranges exactly, recalculate new positions and lengths."""
    lines = text.splitlines()
    at = [i for i, line in enumerate(lines) if line.startswith("@@ ")]
    delta = 0
    for i, j in zip(at, at[1:] + [len(lines)]):
        m = HUNK.fullmatch(lines[i])
        if m is None:
            raise ValueError(lines[i])
        start, count = map(int, m.group(1, 2))
        body = lines[i+1:j]
        if (any(not x or x[0] not in " +-" for x in body) or
                sum(x[0] != "+" for x in body) != count):
            raise ValueError("unexpected hunk body")
        new = sum(x[0] != "-" for x in body)
        lines[i] = f"@@ -{start},{count} +{start + delta},{new} @@{m[5]}"
        delta += new - count
    return "\n".join(lines) + "\n"


def render(raw):
    raw = raw.replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PROJECT:
        raise ValueError("expected the frozen snapshot/project.patch")
    text = raw.decode("utf-8")
    for anchor, header in (("access/htup_details.h", "access/nbtree.h"),
                           ("catalog/pg_am_d.h", "catalog/pg_opfamily_d.h"),
                           ("pgstat.h", "storage/procarray.h")):
        old = f'+#include "{anchor}"\n'
        text = once(text, old, old + f'+#include "{header}"\n')
    old = "+/*\n+ * Stress candidate:"
    text = once(text, old, additions(HELPER) + old)
    text = once(text, "+btcost_version_pressure(PlannerInfo *root, IndexOptInfo *index,",
                "+btcost_version_pressure(PlannerInfo *root, IndexPath *path,")
    old = "+\t\t\t\t\t\tCost *heap_work)\n+{\n"
    text = once(text, old, old + "+\tIndexOptInfo *index = path->indexinfo;\n")
    old = "+\t\t\t\t\t*heap_work = Min(unmarked, pages) * pagecost;\n+\t\t\t\t}\n"
    text = once(text, old, old + additions(CALL))
    text = once(text, "pressure = btcost_version_pressure(root, index,",
                "pressure = btcost_version_pressure(root, path,")
    return recount(text).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = render(args.project.read_bytes())
    with args.output.open("xb") as f:
        f.write(data)
    print(hashlib.sha256(data).hexdigest(), args.output)


if __name__ == "__main__":
    main()
