"""After the stress failure, move the count comparison earlier and price the changed assumptions."""
import sys
from pathlib import Path
import guards as g
import variants as v

def candidate(a,b,name):
    base={"holdten":"ten","early":"xid","earlyoid":"four"}[name]
    out=v.variant(a,b,base)
    gate=g.candidate(a,b,"lease")
    s=gate[v.COST]
    out[g.CACHE]=gate[g.CACHE]
    if base!="ten":
        bt=out[v.BT]
        decl="extern bool lab_covers(Relation heap, int count);\n"
        bt=v.once(bt,v.EXTERN,decl+v.EXTERN)
        start=bt.index("\t\t/* Observed only in the cold branch")
        end=bt.index("\n\t}\n\n\t_bt_relbuf(rel, buf);",start)
        publish=bt[start:end].replace("== batch->numDead)",
               "== batch->numDead &&\n\t\t\tlab_covers(scan->heapRelation, batch->numDead))")
        # No stats access or additional LWLock while holding a leaf buffer.
        bt=bt[:start]+"\t}\n\n\t_bt_relbuf(rel, buf);\n\tif (killedsomething)\n\t{\n"+publish+"\n\t}"+bt[end+len("\n\t}\n\n\t_bt_relbuf(rel, buf);"):]
        out[v.BT]=bt
        s=v.once(s,v.EXTERN,decl+v.EXTERN)
        at=s.index("/* The discovery workload")
        s=s[:at]+"""/* Advisory only. A statistics snapshot can change after publication. */
bool
lab_covers(Relation heap, int count)
{
	PgStat_StatTabEntry local;

	return pgstat_track_counts && btcost_try_stats(heap, &local) &&
		local.tuples_deleted == 0 && local.dead_tuples == count &&
		local.tuples_updated - local.tuples_hot_updated == count;
}

"""+s[at:]
        if base=="four":
            s=v.once(s,"lab_parameter_point(path) &&","lab_parameter_point(path) &&\n\t\t\t\t\t\toldpages > 0 && rel->pages == oldpages &&")
    out[v.COST]=s
    return out

if __name__=="__main__":
    a,b=v.inputs(sys.argv[1])
    a[g.CACHE]=(Path(sys.argv[1])/g.CACHE).read_text(encoding="utf-8")
    for name in ("holdten","early","earlyoid"):
        p=Path(sys.argv[2])/(name+".patch")
        data=g.render(a,candidate(a,b,name))
        if not p.exists():p.write_bytes(data)
        if p.read_bytes()!=data:raise ValueError(p)
