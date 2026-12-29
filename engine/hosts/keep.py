"""Save a complete Workbench run or recheck its ZIP. No database or network."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo
import os
import sys

# SHA-256 of SHA256SUMS in the published Linux kit. Never import code from
# the results. Only materialize the 128 pinned files in a private directory.
KIT = "605ed0ef0ca595913a89dd36a420ca00dc697a0e32fdd3ca26ca974ee5fef338"
ROUNDS = ("check","1","2","3","4","5","6")
LIMIT = 24 * 1024**2


def require(ok,message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def samples():
    for key in ROUNDS:
        for name in ("machine.json","binaries.json","pgbench.json","wall_ns.json",
                     "files.json","t"+key+".tar.gz","y"+key+".tar.gz"):
            yield "samples/"+key+"/"+name


def pinned(read):
    name = "source/SHA256SUMS"
    data = read(name)
    require(digest(data)==KIT,"different Linux kit")
    yield name,data
    for line in data.decode("ascii").splitlines():
        stamp,entry = line.split("  ",1)
        p = "source/"+entry
        data = read(p)
        require(digest(data)==stamp,"changed source file "+entry)
        yield p,data


def directories(path):
    require(path.is_dir() and not path.is_symlink(),"expected a directory")
    return {f.name for f in path.iterdir()}


def local(root,records):
    roots = (root/"source",root,root/"payload/btcost-linux")
    hits = [p for p in roots if (p/"SHA256SUMS").is_file()
            and digest((p/"SHA256SUMS").read_bytes())==KIT]
    require(len(hits)==1,"run in the extracted kit or specify --source")
    require(directories(records)==set(ROUNDS),"need controls and six schedules")
    wanted = set(samples())
    for key in ROUNDS:
        require(directories(records/key)=={p.split("/")[2] for p in wanted if p.split("/")[1]==key},
                "incomplete or unexpected files in "+key)

    def read(name):
        group,rest = name.split("/",1)
        item = (records if group=="samples" else hits[0])/rest
        require(item.is_file() and not item.is_symlink() and item.stat().st_size<=LIMIT,name)
        return item.read_bytes()
    return read


def note(kind,v):
    def get(group,mix,metric):
        return v["placement",group,mix,metric]
    def delta(x,y):
        require(len(x)==len(y)==6,"six schedules")
        return tuple(a-b for a,b in zip(x,y))
    def row(label,obs):
        return f"| {label} | {fmean(obs):+.3f} | {sum(x>0 for x in obs)}/6 |"

    lines = ["# Four readers on Linux","",f"Operator label `{kind}`. Six schedules, 212,336,640 measured calls.",
             "The controls and pgbench are separate. Times are microseconds to",
             "the last reply divided by 960 completed calls. A positive saving",
             "means the live calls finished sooner. They include the choice",
             "and any return to the first scan.","",
             "| Layout | Mix | Unmodified | Live | Saved | Saved with same allocator |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for layout,title in (("wide","Six shared CPUs"),("together","Four pairs")):
        for mix in ("even","packed"):
            x,y,s,a = (fmean(get(layout,mix,k)) for k in ("native","kfixed","stock","rule"))
            require(abs(x-y-s)<1e-8,"time accounting")
            lines.append(f"| {title} | {mix.title()} | {x:.3f} | {y:.3f} | {s:+.3f} | {a:+.3f} |")
    gross,cost,net = (fmean(v["rotation","elapsed","packed",k]) for k in ("gross","cost","net"))
    require(abs(gross-cost-net)<1e-8,"replay accounting")
    lines += ["","Even shares 240 calls on key 7 among four readers. Packed gives",
              "one reader all 240. The other 720 calls use key 8. In the paired",
              "run, each client shares a CPU with its own PostgreSQL backend.","",
              "| Comparison | Mean | Positive schedules |","| --- | ---: | ---: |",
              row("Packed, unmodified, shared minus paired",
                  delta(get("wide","packed","native"),get("together","packed","native"))),
              row("Packed, paired, saved against unmodified",get("together","packed","stock")),
              row("Disagreement, shared minus paired",
                  delta(get("wide","difference","scatter_B"),get("together","difference","scatter_B"))),
              "","Disagreement measures how much the two orders differ on the change",
              "in saving from Even to Packed, keeping the allocator the same.","",
              "On a separate diagnostic build with six shared CPUs on Packed,",
              f"replaying the answer saved {gross:+.3f}. Choosing cost {cost:+.3f} over",
              f"replay, leaving {net:+.3f}. The live numbers already pay for the choice.","",
              "Open [local.html](tables/local.html) offline. Keep the raw records",
              "private until you have reviewed the machine details, process IDs",
              "and timestamps. Check SHA256SUMS before using your copy.","",
              "To rebuild the tables in a fresh directory from a trusted copy, run","",
              "```sh","python3 -B source/engine/hosts/host_report.py samples --out regenerated","```",""]
    return "\n".join(lines).encode()


def rebuild(read,work):
    # The published reader validates each inner archive, SQL, plan, program,
    # CPU assignment, response and observation count before computing times.
    for name,data in pinned(read):
        path = work/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    for name in samples():
        path = work/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(read(name))
    sys.path.insert(0,str(work/"source/engine/hosts"))
    import readback
    import host_report
    from compare_page import write_local
    runs = readback.series(work/"samples")
    target = work/"tables"
    v = host_report.outputs(runs,target)
    kind = runs[0].host["kind"]
    write_local(target/"local.html",kind,v)
    text = note(kind,v)
    (work/"README.md").write_bytes(text)
    paths = sorted(p.relative_to(work).as_posix() for p in work.rglob("*") if p.is_file())
    require(len(paths)==128+49+9+1,"unexpected output count")
    manifest = "".join(digest((work/p).read_bytes())+"  "+p+"\n" for p in paths)
    (work/"SHA256SUMS").write_bytes(manifest.encode("ascii"))
    return text.decode(),paths+["SHA256SUMS"]


def compare(archive,root,names):
    require(sorted(archive.namelist())==sorted(names),"missing, duplicate or additional ZIP entry")
    for n in names:
        require(archive.read(n)==(root/n).read_bytes(),"ZIP mismatch "+n)


def bounds(archive):
    items = archive.infolist()
    require(len(items)==188 and all(x.file_size<=LIMIT for x in items)
            and sum(x.file_size for x in items)<=256*1024**2,"unexpected ZIP size")


def save(target,root,names):
    with target.open("xb") as out:
        with ZipFile(out,"w") as z:
            for n in names:
                # The large records are already compressed. Keep identical
                # bytes on different machines, including the ZIP metadata.
                item = ZipInfo(n)
                item.create_system = 3
                item.external_attr = 0o100600<<16
                z.writestr(item,(root/n).read_bytes())
    with ZipFile(target) as z:
        bounds(z)
        compare(z,root,names)


def main():
    parser = ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("samples",nargs="?",type=Path)
    parser.add_argument("--source",type=Path,help="trusted extracted Linux kit")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--save",type=Path,help="unused path for the private ZIP")
    modes.add_argument("--check",type=Path,help="existing ZIP to recheck offline")
    args = parser.parse_args()
    require(__debug__ and sys.version_info>=(3,10) and sys.flags.isolated,"use python3 -I -B")
    sys.dont_write_bytecode = True
    os.umask(0o077)
    target = args.save or args.check
    with TemporaryDirectory() as temp:
        root = Path(temp)
        if args.save:
            require(args.samples is not None,"specify the samples directory")
            require(not target.exists() and not target.is_symlink(),"use a fresh ZIP name")
            require(args.samples.resolve() not in target.resolve().parents,
                    "save outside the records directory")
            read = local(args.source or Path.cwd(),args.samples)
            info,names = rebuild(read,root)
            save(target,root,names)
        else:
            require(not args.samples and not args.source,"--check only takes a ZIP")
            with ZipFile(target) as z:
                bounds(z)
                info,names = rebuild(z.read,root)
                compare(z,root,names)
    print(info)
    print("Verified",len(names),"files")
    print(digest(target.read_bytes()),"  ",target.name,sep="")


if __name__=="__main__":
    main()
