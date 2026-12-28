"""Separate cost-time, ordinary transient-plan and reuse-time interventions."""
from pathlib import Path
import sys
import variants as v

HERE=Path(__file__).parent.resolve()
CACHE="src/backend/utils/cache/plancache.c"
def candidate(project,compact,name):
    base="three" if name.endswith("small") else "six"
    result=v.variant(project,compact,base)
    s=result[v.COST]
    gate="oldpages > 0 && rel->pages == oldpages"
    if name!="extent":
        # Xmin can remain fixed across a writer that has not committed yet.
        gate="TransactionIdEquals(TransactionXmin, ReadNextTransactionId())"
        s=v.once(s, '#include "utils/snapmgr.h"',
                '#include "access/transam.h"\n#include "utils/snapmgr.h"')
    s=v.once(s,"lab_parameter_point(path))\n\t\t\t\t\t\tdead = 0;",
        "lab_parameter_point(path) &&\n\t\t\t\t\t\t"+gate+")\n\t\t\t\t\t{\n"+
        ("\t\t\t\t\t\troot->glob->transientPlan = true;\n" if name!="extent" else "")+
        "\t\t\t\t\t\tdead = 0;\n\t\t\t\t\t}")
    result[v.COST]=s
    if name.startswith("lease"):
        # Deliberately broad experimental control. Covers *all* transient plans.
        # The two serializations cannot make the check atomic with execution.
        result[CACHE]=v.once(project[CACHE],
            "!TransactionIdEquals(plan->saved_xmin, TransactionXmin))",
            "(!TransactionIdEquals(plan->saved_xmin, TransactionXmin) ||\n"
            "\t\t\t !TransactionIdEquals(TransactionXmin, ReadNextTransactionId())))")
    return result

def render(project,changed):
    return "".join(line for f in changed for line in v.unified_diff(
        project[f].splitlines(True),changed[f].splitlines(True),"a/"+f,"b/"+f)).encode()

def generate(src,dest):
    project,compact=v.inputs(src)
    project[CACHE]=(Path(src)/CACHE).read_text(encoding="utf-8")
    for name in ("extent","horizon","lease","leasesmall"):
        data=render(project,candidate(project,compact,name))
        p=Path(dest)/(name+".patch")
        if not p.exists():
            p.write_bytes(data)
        if p.read_bytes()!=data:
            raise ValueError(name)

if __name__=="__main__":
    generate(*sys.argv[1:])
