"""Control after the twin failure. Abstain on larger-than-expected heap expansion."""
import sys
from pathlib import Path
import guards as g
import variants as v
import second

def candidate(a,b,name):
    out=second.candidate(a,b,{"fit":"earlyoid","fitten":"holdten"}[name])
    out[v.COST]=v.once(out[v.COST],"lab_parameter_point(path) &&",
        """lab_parameter_point(path) &&
						/* Allow one partially filled heap page. Not a density guarantee. */
						unmarked - packed <= ceil(dead / Max(1.0, density)) + 1.0 &&""")
    return out

if __name__=="__main__":
    a,b=v.inputs(sys.argv[1])
    a[g.CACHE]=(Path(sys.argv[1])/g.CACHE).read_text(encoding="utf-8")
    for name in ("fit","fitten"):
        p=Path(sys.argv[2])/(name+".patch")
        data=g.render(a,candidate(a,b,name))
        if not p.exists():p.write_bytes(data)
        if p.read_bytes()!=data:raise ValueError(p)
