"""Keep the hypothesis selection data separate from later tests."""
from pathlib import Path
import sys
import json
import random
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import design
import horizon
import cross
import aliasing
import seen_design


def label(files):
    return {f:s.replace(b"SET random_page_cost",b"SET application_name = 'btprobe';\nSET random_page_cost")
            for f,s in files.items()}


def dev():
    cases={f:s for f,s in horizon.cells().items() if f.startswith("t002844-")}
    cases.update(aliasing.cells())
    cases.update({f:s for f,s in cross.cells().items() if f.startswith("h11-") and "generic" in f})
    return label(cases)


def controls():
    sql={}
    for k,s in design.matrix.build().items():
        sql[k[:-4]+"-first.sql"]=design.first(s)
        sql[k[:-4]+"-prior.sql"]=seen_design.transform(s,True)
    return label(sql)


def new_params(seed=935711):
    history=set()
    for f in (HERE.parent.parent/"snapshot/summaries").glob("t*.json"):
        p=json.loads(f.read_bytes())["params"]
        if p["family"]=="versions":
            history.add(design.key(p))
    for p in json.loads((HERE.parent/"frozen/holdout.json").read_bytes())["fixtures"].values():
        history.add(design.key(p))
    rng=random.Random(seed)
    out={}
    for i in range(16):
        while True:
            p=dict(family="versions",mode="custom" if i%4==2 else "generic",
                   include=i%4==3,n=rng.randint(720,2000),
                   updates=rng.randint(*[(120,670),(715,1220),(1280,1990),(2050,2800)][i//4]),
                   padding=rng.choice([0,2400]),bloat=rng.choice([0,3000]),
                   rpc=rng.choice([1.1,4]))
            if design.key(p) not in history:
                history.add(design.key(p))
                out[f"s{i:02d}"]=p
                break
    return out


def hold():
    src=design.expand(new_params())
    result={}
    for k,s in src.items():
        if not k.endswith("-pinned-analyze.sql"):
            continue
        case=k.split("-")[0]
        # Reuse the two transaction orders of the preceding experiment.
        release=b"ROLLBACK PREPARED 'bt_hold';\n"
        start=b"BEGIN;\nSELECT current_setting('enable_seqscan')"
        stop=b"PREPARE bt_probe("
        cell=seen_design.transform(s,True)
        if not cell.endswith(release) or cell.count(release)!=1:
            raise ValueError(k)
        head,body=cell[:-len(release)].split(start)
        prior,rest=body.split(stop,1)
        for arm in horizon.ARMS:
            before=arm=="pinned-before"
            check=b"SELECT 1 / ((count(*) = %d)::int) AS pin_ok FROM pg_prepared_xacts \\gset\n"
            result[f"{case}-{arm}.sql"]=(
                head + (release if before else b"") + check % int(not before) +
                start + prior + b"COMMIT;\n" + (b"" if before else release) +
                check % 0 + b"BEGIN;\n" + stop + rest)
    return label(result)


if __name__=="__main__":
    for name in sys.argv[2:]:
        fn={"dev":dev,"refine":dev,"controls":controls,"hold":hold}[name]
        design.save(fn(),Path(sys.argv[1])/name)
