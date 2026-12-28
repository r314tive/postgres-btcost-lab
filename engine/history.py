"""Exact finite decision problem conditional on the two histories measured in t002844."""
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
import evidence
import paired
from trial import require


def solve(rows):
    table = {}
    for arm in ("pinned-before","pinned-after"):
        block = {}
        for build in ("project","seen"):
            pairs = [r for r in rows if r["case"]=="t002844" and r["arm"]==arm and r["build"]==build]
            require(len(pairs)==2 and {r["rep"] for r in pairs}=={0,1}, "missing round")
            def record(r):
                hot, cold, prior = [paired.measure(p) for p in
                    (r["plans"]["hot"],r["plans"]["cold"],r["catalog"]["prior"])]
                return dict(hot=hot.b, cold=cold.b, prior=prior.b, path=hot.shape,
                            cost=r["plans"]["hot"]["Plan"]["Total Cost"])
            a,b = map(record,pairs)
            require(a==b,"drift prevents using a single value per cell")
            block[build]=a
        require(block["project"]["prior"]==block["seen"]["prior"],"different prior charge")
        require((block["project"]["path"],block["seen"]["path"])==("V","U"), "path changed")
        table[arm]=block
    early, late = table.values()
    def diff(row, keys):
        return sum(row["seen"][k]-row["project"][k] for k in keys)
    def rule(keys):
        gain, loss = -diff(early,keys),diff(late,keys)
        require(gain>0 and loss>0,"not a crossover")
        p = Q(loss,gain+loss)
        q = 1-p
        require(p*gain==(1-p)*loss and (1-q)*gain==q*loss,"boundary")
        return dict(gain=gain,loss=loss,early_share_tie=str(p),
                    optimal_worst_case_fixed="project" if gain<loss else "seen" if gain>loss else "tie",
                    minimax_random_seen_share=str(q),worst_expected_regret=str(q*loss),
                    equal_mix_value_of_perfect_signal=str(Q(min(loss,gain),2)))
    return dict(observed=table, hot=rule(["hot"]), sequence=rule(["prior","hot","cold"]))


if __name__=="__main__":
    path = Path(__file__).parent/"history.json"
    payload = (json.dumps(solve(evidence.verify()["horizon"]),indent=2,sort_keys=True)+"\n").encode()
    if sys.argv[1:]==["--write"]:
        path.write_bytes(payload)
    require(path.read_bytes()==payload,"history report changed")
    print(payload.decode())
