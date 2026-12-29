"""Replay each of the four statement assignments and check their positions."""
import json
import sys

import rotation as f
import check_price as price
from rotation import study,require
from followup import Followup

SOURCE = f.digest((study.earlier.inputs.OLD/"wire.c").read_bytes()+f.program())


def positions(groups):
    require(sorted(g["rotation"] for g in groups)==[0,1,2,3],"offsets")
    require(all(len(g["blocks"])==64 for g in groups),"incomplete series")
    for slot in zip(*(g["blocks"] for g in groups)):
        require(sorted(b[1] for b in slot)==[0,1,2,3],"unbalanced arm")
        require(len({(b[0],*b[2:5]) for b in slot})==1,"changed workload")


def client(data,stage,job):
    positions(data["groups"])
    yield from price.client(data,stage,job,fixture=f,source=SOURCE)


def tables(rows):
    import rotate_stats
    yield "openings",list(price.openings(rows,readers=(4,),repeats=48))
    yield from rotate_stats.tables(rows)


if __name__=="__main__":
    if len(sys.argv)==1:
        before = json.loads((f.q.HERE/"tables/binaries.json").read_bytes())
        here = json.loads((f.HERE/"tables/binaries.json").read_bytes())
        require(all(here[k]==v for k,v in before.items()),"changed price binary")
    Followup(f,"rotate",client,tables,64,141557760,price.ADDED).main()
