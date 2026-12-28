"""Pathological coverage control. A narrow exact range can game loss counts."""
from pathlib import Path
import sys
import variants as v

def candidate(project,compact):
    d=v.variant(project,compact,"packed")
    s=d[v.BT]
    s=v.once(s,"uint16 lab_slot[2]","uint16 lab_slot")
    s=v.once(s,"== 4, \"feedback","== 2, \"feedback")
    s=v.once(s,"indexid - FirstNormalObjectId <= PG_UINT16_MAX","indexid - FirstNormalObjectId <= 31")
    s=v.once(s,"lab_slot[1] == indexid - FirstNormalObjectId","(lab_slot >> 11) == indexid - FirstNormalObjectId")
    s=v.once(s,"lab_slot[0] == updates","(lab_slot & 2047) == updates")
    s=v.once(s,"RelationGetRelid(rel) - FirstNormalObjectId > PG_UINT16_MAX","RelationGetRelid(rel) - FirstNormalObjectId > 31")
    s=s.replace("PG_UINT16_MAX","2047")
    s=v.once(s,"lab_slot[0] = (uint16) batch->numDead;\n\t\t\t\tlab_slot[1] = (uint16) (RelationGetRelid(rel) - FirstNormalObjectId);",
        "lab_slot = (uint16) (batch->numDead |\n\t\t\t\t\t((RelationGetRelid(rel) - FirstNormalObjectId) << 11));")
    d[v.BT]=s.replace("lab_slot[0]","lab_slot")
    return d

if __name__=="__main__":
    a,b=v.inputs(sys.argv[1])
    patch=v.render(a,candidate(a,b))
    p=Path(sys.argv[2])/"tiny.patch"
    if not p.exists():
        p.write_bytes(patch)
    if p.read_bytes()!=patch:
        raise ValueError(p)
