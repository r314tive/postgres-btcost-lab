"""Instrument the exact point where compact suppresses the estimated heap work."""
import sys
import variants as v
from pathlib import Path

def build(source):
    a,d=v.inputs(source)
    prototype="extern void lab_slot_values(Oid *idx, TransactionId *xid, int *n);"
    d[v.BT]=v.once(d[v.BT],"static int lab_batch_dead;","static int lab_batch_dead;\n"+prototype+"""

void
lab_slot_values(Oid *idx, TransactionId *xid, int *n)
{
	*idx = lab_marked;
	*xid = lab_xmax;
	*n = lab_batch_dead;
}""")
    c=v.once(d[v.COST],v.EXTERN,v.EXTERN+"\n"+prototype)
    d[v.COST]=v.once(c,"lab_parameter_point(path))\n\t\t\t\t\t\tdead = 0;",
        """lab_parameter_point(path))
					{
						Oid idx;
						TransactionId xid;
						int n;

						lab_slot_values(&idx, &xid, &n);
						elog(NOTICE, "LABSLOT %u %u %d %.0f %.0f %.0f %.0f %.0f %d",
							 idx, xid, n, (double) local.dead_tuples,
							 (double) local.tuples_updated, (double) local.tuples_hot_updated,
							 (double) local.tuples_deleted, (double) rel->pages, oldpages);
						dead = 0;
					}""")
    return v.render(a,d)

if __name__=="__main__":
    data=build(sys.argv[1])
    p=Path(sys.argv[2])/"probe.patch"
    if not p.exists():p.write_bytes(data)
    if p.read_bytes()!=data:raise ValueError(p)
