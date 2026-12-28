"""Freeze the validation recipe at a newly drawn population, after development."""
from pathlib import Path
import json
import sys
import fixtures
from trial import sha
import run_signal

HERE=Path(__file__).parent.resolve()
BUILDS=["project","trace","pulse","guard"]
SEED=2915


def inputs():
    files=["run_signal.py","fixtures.py","guard.py","generate.py","aliasing.py",
           "../trial.py","../design.py","../seen_design.py","../../snapshot/versions_sweep.py",
           "../../snapshot/project.patch","patches/trace.patch","patches/guard.patch","patches/pulse.patch"]
    return dict(seed=935711, fixtures=fixtures.new_params(),
                patches_and_code={k:sha((HERE/k).read_bytes()) for k in files},
                sql={k:sha(s) for k,s in fixtures.hold().items()},
                queue=run_signal.schedule(fixtures.hold(),BUILDS,SEED,1))


if __name__=="__main__":
    data=inputs()
    d=Path(sys.argv[1])
    builds={}
    for name in ("dev","refine"):
        recipe=json.loads((d/"results"/name/"schedule.json").read_bytes())
        builds.update(recipe["binaries"])
    data["binaries"]={k:builds[k] for k in BUILDS}
    with (HERE/"freeze.json").open("xb") as out:
        out.write((json.dumps(data,sort_keys=True,indent=1)+"\n").encode())
