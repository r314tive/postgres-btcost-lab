"""Measure action costs from the restored-key witnesses. No planner simulation."""
from fractions import Fraction
import json
from pathlib import Path
import verify as v
from verify import measure,require,probes,previous,sha

def pair(rows,name):
    lookup={(r["build"],r["arm"][-1]):r for r in rows if r["case"]==name}
    require(len(lookup)==4,name)
    stamps=[]
    costs=[]
    for key in ("6","7"):
        a,b=[lookup[k,key] for k in ("project","probe")]
        hot=[measure(r["plans"]["hot"]) for r in (a,b)]
        events=b["catalog"]["accepted"]
        if not events or [p.shape for p in hot]!=["V","U"]:
            return dict(matched=False,reason="no measured V versus U contrast")
        require(all(e==events[0] for e in events),name)
        stamps.append(dict(slot_and_table=events[0],states=b["catalog"]["steps"],
            prior_B=measure(previous(b)).b,total_cost=b["plans"]["hot"]["Plan"]["Total Cost"]))
        costs.append({k:dict(first=measure(r["plans"]["hot"]).b,
            sequence=measure(previous(r)).b+sum(measure(p).b for p in probes(r).values()))
            for k,r in (("V",a),("U",b))})
    files=v.w.twins()
    suffix=[files[name+"-pinned-key"+k+".sql"].split(b"SELECT dblink_exec('writer','COMMIT');\n")[1] for k in "67"]
    require(suffix[0]==suffix[1],"reader suffixes changed")
    result=dict(matched=stamps[0]==stamps[1],observations=stamps,reader_sha=sha(suffix[0]),
        other_key=costs[0],target_key=costs[1],thresholds={})
    for field in ("first","sequence"):
        gain=costs[0]["V"][field]-costs[0]["U"][field]
        loss=costs[1]["U"][field]-costs[1]["V"][field]
        if gain>0 and loss>0:
            result["thresholds"][field]=dict(gain=gain,loss=loss,
                max_target_probability=str(Fraction(gain,gain+loss)),
                minimax_regret=str(Fraction(gain*loss,gain+loss)))
    return result

def outputs(records):
    rows=records["detail"]
    data={name:pair(rows,name) for name in ("silent","normal","short")}
    for d in rows:
        twin=next(r for r in records["twins"] if
            r["case"]==d["case"] and r["arm"]==d["arm"] and r["rep"]==0 and
            r["build"]==("compact" if d["build"]=="probe" else "project"))
        require(d["source_sha"]==twin["source_sha"],d["case"])
        require([measure(p) for p in probes(d).values()]==[measure(p) for p in probes(twin).values()],
            "different measured plans in diagnostic run")
    out={"boundary.json":(json.dumps(data,indent=2,sort_keys=True)+"\n").encode()}
    for f,sql in v.w.twins().items():
        if f.startswith("normal-") or f.startswith("silent-"):
            out["sql/"+f]=v.trial.wrap(sql.decode()).encode()
    for f,sql in v.w.race().items():
        if f.startswith("repeat-"):
            out["sql/"+f]=v.trial.wrap(sql.decode()).encode()
    return out

if __name__=="__main__":
    import sys
    for f,body in outputs(v.verify(stages=["detail","twins"])).items():
        p=Path(__file__).parent/f
        if "--write" in sys.argv:
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(body)
        require(p.read_bytes()==body,f)
        print(f,sha(body))
