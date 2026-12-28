"""Generate seen.patch from frozen project.patch. Python >= 3.9, no Git.

python3 -B seen.py /path/to/snapshot/project.patch new/seen.patch
Output must be new. Apply only to pristine PostgreSQL 9a96fa1fb5bb.
"""
import argparse
import hashlib
from pathlib import Path
import re


PROJECT = "56c70ba0f8e24743a189c47f7f9ab36afda309994cdc2744466624788b190e5a"
HUNK = re.compile(r"^@@ -(\d+),(\d+) \+(\d+),(\d+) @@(.*)$")

HELPER = """/*
 * seen: only the heap part of the stress price can receive credit.
 * A local, unflushed interval with one B-tree search, one successful
 * heap visit and more than one returned TID is compatible with a plain
 * scan of one visible row and its older versions. A bitmap-only search
 * cannot by itself charge a successful heap visit to this index.
 *
 * These counters cannot identify the key, prove LP_DEAD, distinguish
 * an index-only probe that fetched the heap, or date the prior scan.
 * One search is a deliberately narrow experimental window.
 */
static double
btcost_seen(Relation heap, IndexPath *path)
{
	IndexOptInfo *index = path->indexinfo;
	IndexClause *ic;
	RestrictInfo *ri;
	PgStat_RelationStatus *pending;
	PgStat_IndexCounts seen;
	Snapshot	snap;

	/* Caller checked unique, immediate, complete, real point search. */
	if (index->nkeycolumns != 1 || index->indexkeys[0] <= 0 ||
		index->indexprs != NIL || path->path.param_info != NULL ||
		list_length(path->indexclauses) != 1 || !ActiveSnapshotSet())
		return 0.0;
	ic = linitial_node(IndexClause, path->indexclauses);
	if (ic->lossy || ic->indexcol != 0 || list_length(ic->indexquals) != 1)
		return 0.0;
	ri = linitial_node(RestrictInfo, ic->indexquals);
	if (!IsA(ri->clause, OpExpr) ||
		!op_strict(((OpExpr *) ri->clause)->opno))
		return 0.0;

	pending = find_relstat_entry_kind(PGSTAT_KIND_INDEX, index->indexoid);
	if (pending == NULL)
		return 0.0;
	seen = pending->idx;
	pfree(pending);
	if (seen.numscans != 1 || seen.tuples_fetched != 1 ||
		seen.tuples_returned <= seen.tuples_fetched)
		return 0.0;

	/*
	 * Even after an observed scan, decline credit if an old snapshot
	 * could still pin versions. The current horizon does not establish
	 * what that earlier scan could mark. ProcArray scan, lab only.
	 */
	snap = GetActiveSnapshot();
	if (snap->snapshot_type != SNAPSHOT_MVCC || snap->takenDuringRecovery ||
		!TransactionIdIsNormal(snap->xmax) ||
		!TransactionIdEquals(snap->xmin, snap->xmax) ||
		TransactionIdPrecedes(GetOldestNonRemovableTransactionId(heap),
							  snap->xmax))
		return 0.0;
	return (double) (seen.tuples_returned - seen.tuples_fetched);
}

"""

CALL = """					/* LP_DEAD can save heap visits, never assume fewer leaves. */
					dead = Max(0.0, dead - credit);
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
    old = '+#include "pgstat.h"\n'
    text = once(text, old, old + '+#include "storage/procarray.h"\n')
    old = "+/*\n+ * Stress candidate:"
    text = once(text, old, additions(HELPER) + old)
    text = once(text, "+btcost_version_pressure(PlannerInfo *root, IndexOptInfo *index,",
                "+btcost_version_pressure(PlannerInfo *root, IndexPath *path,")
    old = "+\t\t\t\t\t\tCost *heap_work)\n+{\n"
    text = once(text, old, old + "+\tIndexOptInfo *index = path->indexinfo;\n")
    old = "+\t\t\t\t\tdouble\t\tpagecost;\n"
    text = once(text, old, old + "+\t\t\t\t\tdouble\t\tcredit = btcost_seen(heap, path);\n")
    old = "+\t\t\t\t\tpages = ceil(dead / Max(1.0, density));\n"
    text = once(text, old, additions(CALL) + old)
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
