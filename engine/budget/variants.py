"""Derive one-field ablations of the frozen compact patch on the project baseline.

Pass a pristine PostgreSQL source directory and a directory for the incremental
patches. Only two source files are copied to a temporary directory. The sizes
are sizeof the C feedback slot per backend, excluding linker alignment. No
candidate remembers the queried key. Packed accepts exactly OIDs 16384..81919
on this revision and positive batch counts through 65535. Both boundaries are
checked on publication and comparison. Other indexes get no feedback.

Three stores a 13-bit OID offset 0..8191 and an 11-bit count 1..2047.
Concatenation is injective on that domain. Word zero means no feedback.
Ten retains all three compact fields. The publication predicate requires
numDead == lastItem - firstItem, bounded by maxitemsbatch - 1. In nbtree.c
maxitemsbatch is MaxTIDsPerBTreePage, defined in access/nbtree.h as the page
payload divided by sizeof(ItemPointerData). Even 32768 / 6 < 65536. The
compile-time bound in ten ensures that this assumption holds on the host.
"""
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1] / "snapshot/project.patch"
COMPACT = HERE.parent / "signal/patches/compact.patch"
BT = "src/backend/access/nbtree/nbtree.c"
COST = "src/backend/utils/adt/selfuncs.c"
SIZES = dict(eight=8, xid=8, six=6, four=4, packed=4, two=2, one=1, zero=0, ten=10, three=3)
EXTERN = "extern bool lab_recent_mark(Oid indexid, double updates);"
CALL = "lab_recent_mark(index->indexoid, local.dead_tuples)"
SNAP = """\
	Snapshot snap;

	if (!ActiveSnapshotSet())
		return false;
	snap = GetActiveSnapshot();
	return snap->snapshot_type == SNAPSHOT_MVCC && !snap->takenDuringRecovery"""


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected a unique match for {old!r}")
    return text.replace(old, new)


def apply(root, patch):
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn",
                    str(patch.resolve())], cwd=root, check=True)


def inputs(source):
    if sha256(PROJECT.read_bytes()).hexdigest() != "56c70ba0f8e24743a189c47f7f9ab36afda309994cdc2744466624788b190e5a":
        raise ValueError("project.patch changed")
    if sha256(COMPACT.read_bytes()).hexdigest() != "bc0ecba18e33f1e6e945ef822e51b6732742a75996bcfbeb37d41c8b7a622ac8":
        raise ValueError("compact.patch changed")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for f in (BT, COST):
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            data = (Path(source) / f).read_bytes().replace(b"\r\n", b"\n")
            (root / f).write_bytes(data)
        apply(root, PROJECT)
        project = {f: (root / f).read_text(encoding="utf-8") for f in (BT, COST)}
        apply(root, COMPACT)
        compact = {f: (root / f).read_text(encoding="utf-8") for f in (BT, COST)}
    return project, compact


def slot(name):
    """C declaration, occupied flag, match predicate and publication statements."""
    oid = "RelationGetRelid(rel)"
    count = "batch->numDead"
    if name == "ten":
        decl, valid, match, writes = slot("six")
        return ("uint16 lab_slot[5]", valid,
                match + " &&\n\t\t(((uint32) lab_slot[4] << 16) | lab_slot[3]) == snap->xmax",
                writes + ["lab_slot[3] = (uint16) scan->xs_snapshot->xmax;",
                          "lab_slot[4] = (uint16) (scan->xs_snapshot->xmax >> 16);"])
    if name == "three":
        return ("uint8 lab_slot[3]", "(lab_slot[0] | lab_slot[1] | lab_slot[2])",
                "indexid >= FirstNormalObjectId &&\n"
                "\t\tindexid - FirstNormalObjectId <= 8191 &&\n"
                "\t\tupdates > 0 && updates <= 2047 &&\n"
                "\t\t(((uint32) lab_slot[2] << 5) | (lab_slot[1] >> 3)) == indexid - FirstNormalObjectId &&\n"
                "\t\t(((lab_slot[1] & 7) << 8) | lab_slot[0]) == updates",
                [f"uint32 offset = {oid} - FirstNormalObjectId;", "",
                 f"lab_slot[0] = (uint8) ({count} & 255);",
                 f"lab_slot[1] = (uint8) (((offset & 31) << 3) | ({count} >> 8));",
                 "lab_slot[2] = (uint8) (offset >> 5);"])
    if name in ("eight", "xid"):
        other = ("updates", count) if name == "eight" else ("snap->xmax", "scan->xs_snapshot->xmax")
        return ("uint32 lab_slot[2]", "lab_slot[0]",
                f"lab_slot[0] == indexid && lab_slot[1] == {other[0]}",
                [f"lab_slot[0] = {oid};", f"lab_slot[1] = {other[1]};"])
    if name == "six":
        # The array has no trailing padding, even when Oid is 4-byte aligned.
        return ("uint16 lab_slot[3]", "lab_slot[0]",
                "lab_slot[0] == updates &&\n"
                "\t\t(((uint32) lab_slot[2] << 16) | lab_slot[1]) == indexid",
                [f"lab_slot[0] = (uint16) {count};", f"lab_slot[1] = (uint16) {oid};",
                 f"lab_slot[2] = (uint16) ({oid} >> 16);"])
    if name == "packed":
        return ("uint16 lab_slot[2]", "lab_slot[0]",
                "indexid >= FirstNormalObjectId &&\n"
                "\t\tindexid - FirstNormalObjectId <= PG_UINT16_MAX &&\n"
                "\t\tlab_slot[1] == indexid - FirstNormalObjectId && lab_slot[0] == updates",
                [f"lab_slot[0] = (uint16) {count};",
                 f"lab_slot[1] = (uint16) ({oid} - FirstNormalObjectId);"])
    if name == "four":
        return "Oid lab_slot", "lab_slot", "lab_slot == indexid", [f"lab_slot = {oid};"]
    if name == "two":
        return ("uint16 lab_slot", "lab_slot", "lab_slot == updates",
                [f"lab_slot = (uint16) {count};"])
    if name == "one":
        return "bool lab_slot", "lab_slot", "true", ["lab_slot = true;"]
    raise ValueError(name)


def variant(project, compact, name):
    cost = compact[COST]
    if name == "zero":
        # Preserve the snapshot filter without any nbtree.c state or publication.
        cost = once(cost, "\n" + EXTERN + "\n", "")
        helper = "static bool\nlab_snapshot_ok(void)\n{\n" + SNAP + ";\n}\n\n"
        cost = once(cost, "/* The discovery workload", helper + "/* The discovery workload")
        return {BT: project[BT], COST: once(cost, CALL, "lab_snapshot_ok()")}

    decl, valid, match, writes = slot(name)
    bt = compact[BT]
    start = bt.index("static Oid lab_marked;")
    end = bt.index("\n}", start)
    state = (
        '#include "utils/snapmgr.h"\n#include "utils/snapshot.h"\n\n'
        f'static {decl};\n'
        f'StaticAssertDecl(sizeof(lab_slot) == {SIZES[name]}, "feedback payload size");\n\n'
        "bool\nlab_recent_mark(Oid indexid, double updates)\n{\n" +
        SNAP.replace("!ActiveSnapshotSet()", f"!{valid} || !ActiveSnapshotSet()") +
        ("" if name == "one" else " &&\n\t\t" + match) + ";")
    if name == "ten":
        state = once(state, "\nbool\nlab_recent_mark",
                     '\nStaticAssertDecl(MaxTIDsPerBTreePage <= PG_UINT16_MAX, "batch count fits");\n'
                     'bool\nlab_recent_mark')
    bt = bt[:start] + state + bt[end:]
    bt = once(bt, "OidIsValid(lab_marked)", valid)
    clear = "memset(lab_slot, 0, sizeof(lab_slot));" if name == "three" else valid + " = 0;"
    bt = once(bt, "lab_marked = InvalidOid;", clear)
    # Discard stale state even if an intervening scan produced an out-of-range batch.
    if name in ("six", "two", "packed", "ten", "three"):
        check = "batch->numDead <= 0 || batch->numDead > PG_UINT16_MAX"
        if name == "packed":
            check += " ||\n\t\t\t\tRelationGetRelid(rel) - FirstNormalObjectId > PG_UINT16_MAX"
        if name == "three":
            check = ("batch->numDead <= 0 || batch->numDead > 2047 ||\n"
                     "\t\t\t\tRelationGetRelid(rel) - FirstNormalObjectId > 8191")
        else:
            match_count = f"{valid} == updates"
            bt = once(bt, match_count, "updates > 0 && updates <= PG_UINT16_MAX &&\n\t\t" + match_count)
        body = (f"if ({check})\n\t\t\t\t{clear}\n\t\t\telse\n\t\t\t{{\n"
                + "".join(("\t\t\t\t" + line if line else "") + "\n" for line in writes)
                + "\t\t\t}")
    else:
        body = "\n\t\t\t".join(writes)
    old = ("lab_marked = RelationGetRelid(rel);\n"
           "\t\t\tlab_xmax = scan->xs_snapshot->xmax;\n"
           "\t\t\tlab_batch_dead = batch->numDead;")
    return {BT: once(bt, old, body), COST: cost}


def render(project, changed):
    return "".join(line for f in (BT, COST) for line in unified_diff(
        project[f].splitlines(True), changed[f].splitlines(True), "a/" + f, "b/" + f)).encode()


def generate(source, output):
    project, compact = inputs(source)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name in SIZES:
        patch = render(project, variant(project, compact, name))
        path = output / (name + ".patch")
        if not path.exists():
            path.write_bytes(patch)
        if path.read_bytes() != patch:
            raise ValueError(f"unexpected contents in {path}")
        print(name, SIZES[name], sha256(patch).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: variants.py PG_SOURCE DEST_DIR")
    generate(*sys.argv[1:])
