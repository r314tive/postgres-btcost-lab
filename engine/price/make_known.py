"""Add one diagnostic to the existing kfixed patch. Keep the planner unchanged."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"rules/patches/kfixed.patch"
NODE = b"src/backend/executor/nodeIndexscan.c"


def patch():
    source = BASE.read_bytes()
    marker = b"+++ b/"+NODE+b"\n"
    assert source.count(marker)==1
    head,body = source.split(marker)
    body,tail = body.split(b"--- a/",1)
    hunk,body = body.split(b"\n",1)
    assert hunk == b"@@ -1854,3 +1854,499 @@"
    old = body
    hook = (HERE/"known.c").read_bytes()
    assert hook.endswith(b"\n")
    for x,y in (
        (b"+\t\tlab_select(s);\n",b"+\t\tprice_select(s);\n"),
        (b'+\tExplainPropertyText("Native route"',b'+\tprice_explain(es);\n+\tExplainPropertyText("Native route"'),
        (b"+static TupleTableSlot *\n+lab_exec",b"".join(
            b"+"+line for line in hook.splitlines(keepends=True))+b"+\n+static TupleTableSlot *\n+lab_exec")
    ):
        assert body.count(x)==1, x
        body = body.replace(x,y)
    assert old.count(b"\n")==499
    hunk = b"@@ -1854,3 +1854,%d @@\n" % body.count(b"\n")
    return head+marker+hunk+body+b"--- a/"+tail


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit("use python3 -B make_known.py NEW_PATCH")
    with Path(sys.argv[1]).open("xb") as f:
        f.write(patch())
