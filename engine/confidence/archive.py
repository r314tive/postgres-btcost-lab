"""Package a local reproduction bundle. No runtime credentials or VM files."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib,sys

def make(dest):
    root=Path(__file__).resolve().parents[2]
    base=root/'engine/confidence'
    other=['COPYRIGHT.postgresql','snapshot/compile.sh','snapshot/project.patch',
           'engine/trial.py','engine/budget/driver.py','engine/signal/run_signal.py',
           'engine/dispatch/timing.py','engine/dispatch/exec.c','engine/dispatch/paths.c','engine/dispatch/plan.c']
    from regenerate import DEPS
    include=[root/f for f in sorted(set(other+DEPS))]
    include.extend(f for f in base.rglob('*') if f.is_file() and f.name!='draft.md'
        and f.suffix in ('.md','.py','.sh','.json','.gz','.sql','.h','.inc','.c','.csv','.patch','.tap','.html','.js')
        and f.parent in (base,base/'tables',base/'patches'))
    names={}
    with ZipFile(dest,'w',compression=ZIP_DEFLATED,compresslevel=7) as z:
        def store(name,blob):
            item=ZipInfo(name)
            item.create_system=3
            item.external_attr=0o100644 << 16
            z.writestr(item,blob,compress_type=ZIP_DEFLATED,compresslevel=7)
        for f in sorted(include,key=lambda p:p.relative_to(root).as_posix()):
            name=f.relative_to(root).as_posix()
            blob=f.read_bytes()
            # Source dependencies follow the repository's eol=lf policy.
            # Do not convert receipts, measured inputs, CSV, TAP, or patches.
            if f.suffix=='.py' and f.parent!=base:blob=blob.replace(b'\r\n',b'\n')
            if f.suffix!='.gz':
                assert b'Users'+bytes([92])+Path.home().name.encode() not in blob and b'Codex-Work-'+Path.home().name.encode() not in blob,name
            names[name]=hashlib.sha256(blob).hexdigest()
            store(name,blob)
        store('SHA256SUMS',''.join(h+'  '+name+'\n' for name,h in names.items()))
        store('START.txt','Open engine/confidence/results.md. See engine/confidence/README.md to reproduce the measurements.\n')
    with ZipFile(dest) as z:
        assert z.testzip() is None
        for name,h in names.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
    print(len(names),'verified files, bytes',dest.stat().st_size)
if __name__=='__main__':make(Path(sys.argv[1]))
