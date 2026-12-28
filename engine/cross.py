"""Post-selection diagnostic. Vary INCLUDE and plan mode independently on three histories."""
from pathlib import Path
import json
import sys
import design
from seen_design import transform

CASES = ("h04","h06","h11")
BUILDS = ("project","seen")
ARMS = tuple(f"released-{layout}-{mode}" for layout in ("plain","include")
             for mode in ("generic","custom"))


def cells():
    frozen = json.loads((Path(__file__).parent / "frozen/holdout.json").read_bytes())
    files = {}
    for arm in ARMS:
        _, layout, mode = arm.split("-")
        configs = {k:dict(frozen["fixtures"][k],include=layout=="include",mode=mode) for k in CASES}
        sql = design.expand(configs)
        for k in CASES:
            files[k+"-"+arm+".sql"] = transform(sql[k+"-released-analyze.sql"],True)
    return files


if __name__=="__main__":
    design.save(cells(),Path(sys.argv[1])/"cross")
