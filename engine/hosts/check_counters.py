"""Sanity check for the separate Linux scheduler counters in the paired boots."""
from collections import Counter
from pathlib import Path
import json
import tarfile

from workload import require,digest,ROUNDS

HERE = Path(__file__).resolve().parent
EXPECTED = Counter(client=230400,backend=230400,rotation=589824)


def counters(block,placement):
    wall,overhead = block[5:7]
    require(wall>0 and overhead>0,"block clocks")
    fields = (("client",4),("backend",7)) if placement else (("rotation",3),)
    for worker in block[7:]:
        require(len(worker)==(16 if placement else 6),"worker record")
        for label,j in fields:
            cpu,waiting = worker[j:j+2]
            require(0<cpu<=wall,"CPU exceeds the query block")
            require(0<=waiting and cpu+waiting<=wall+overhead,"outside the outer span")
            yield label


def check(folder):
    counts = Counter()
    for key in ROUNDS[1:]:
        sample = folder/key
        manifest = json.loads((sample/"files.json").read_bytes())
        for part in ("t","y"):
            stage = part+key
            path = sample/(stage+".tar.gz")
            require(digest(path.read_bytes())==manifest[path.name],"sample digest")
            field = "place" if part=="t" else "rotate"
            clusters = set()
            with tarfile.open(path,"r|gz") as t:
                for m in t:
                    i = Path(m.name).stem
                    if not i.isdigit():
                        continue
                    require(i not in clusters,"duplicate cluster")
                    clusters.add(i)
                    row = json.load(t.extractfile(m))
                    require(row["stage"]==stage and row["wb"]["status"]=="passed","Workbench")
                    groups = row["catalog"]["steps"][field]["groups"]
                    for group in groups:
                        for block in group["blocks"]:
                            counts.update(counters(block,field=="place"))
            require(clusters=={f"{i:04d}" for i in range(96)},"missing cluster")
    require(counts==EXPECTED,"unexpected number of counters")
    return sum(counts.values())


if __name__=="__main__":
    require(__debug__,"run without -O")
    for mode in ("default","poll"):
        print(mode,check(HERE/mode/"samples"),"per-process differences checked")
