"""Conservative follow-up to the DELETE + INSERT failure. Preserve the proof-of-mark hook."""
from pathlib import Path
import sys
import random
import json
import fixtures
from fixtures import design, label, seen_design
import reinsert
from generate import COST, BT, READ, HEAP, render, once
from guard import guard


def compact(source):
    changed=guard(source)
    c=changed[COST]
    c=once(c,"/* Abstain unless the batch covers the table-wide non-HOT update count. */",
           "/* An indexed update does not account for a delete/reinsert chain. */")
    c=once(c,"if (lab_recent_mark(index->indexoid,\n"
             "                                        local.tuples_updated - local.tuples_hot_updated) &&",
           "if (local.tuples_deleted == 0 &&\n"
           "                        local.dead_tuples == local.tuples_updated - local.tuples_hot_updated &&\n"
           "                        lab_recent_mark(index->indexoid, local.dead_tuples) &&")
    changed[COST]=c
    return changed


def repair():
    return dict(fixtures.dev(),**reinsert.cells())


def params(seed=940127):
    rng=random.Random(seed)
    spec={}
    for i in range(12):
        spec[f"z{i:02d}"]=dict(family="versions",mode="custom" if i%6==4 else "generic",
                                include=i%6==5,n=rng.randint(1050,2000),
                                updates=rng.randint(350,1240) if i<6 else rng.randint(760,1780),
                                padding=2400 if i%6==3 else 0,bloat=0,
                                rpc=rng.choice([1.1,4]))
    old=list(fixtures.new_params().values())
    old+=list(json.loads((fixtures.HERE.parent/"frozen/holdout.json").read_bytes())["fixtures"].values())
    for f in (fixtures.HERE.parent.parent/"snapshot/summaries").glob("t*.json"):
        p=json.loads(f.read_bytes())["params"]
        if p["family"]=="versions":
            old.append(p)
    keys=set(map(design.key,spec.values()))
    if len(keys)!=len(spec) or keys.intersection(map(design.key,old)):
        raise ValueError("fixture reused")
    return spec


def fresh():
    out={}
    for name,sql in design.expand(params()).items():
        if not name.endswith("-pinned-analyze.sql"):
            continue
        key=name.split("-")[0]
        cell=seen_design.transform(sql,True)
        release=b"ROLLBACK PREPARED 'bt_hold';\n"
        marker=b"BEGIN;\nSELECT current_setting('enable_seqscan')"
        if not cell.endswith(release) or cell.count(release)!=1 or cell.count(marker)!=1:
            raise ValueError(name)
        left,right=cell[:-len(release)].split(marker)
        prior,post=right.split(b"PREPARE bt_probe(",1)
        check=b"SELECT 1 / ((count(*) = %d)::int) AS pin_ok FROM pg_prepared_xacts \\gset\n"
        for arm in ("pinned-before","pinned-after"):
            early=arm=="pinned-before"
            out[key+"-"+arm+".sql"]=(left+(release if early else b"")+check%int(not early)+marker+
                prior+b"COMMIT;\n"+(b"" if early else release)+check%0+b"BEGIN;\nPREPARE bt_probe("+post)
    return label(out)


if __name__=="__main__":
    target=Path(sys.argv[1])
    source={k:(target/k).read_text(encoding="utf-8") for k in (COST,BT,READ,HEAP)}
    out=Path(sys.argv[2])
    with (out/"compact.patch").open("xb") as f:
        f.write(render(source,compact))
    for stage,files in [("repair",repair()),("fresh",fresh())]:
        design.save(files,Path(sys.argv[3])/stage)
