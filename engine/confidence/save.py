"""Bundle the immutable input manifests, SQL and Workbench receipts only."""
from pathlib import Path
import hashlib,json,tarfile,io,sys,re,gzip
from evidence import require,digest
def add(tar,path,blob):
    require(not re.search(rb'password|/home/|[A-Za-z]:[\\/]|@',blob,re.I),path)
    home=Path.home()
    if home.parent.name.casefold()=='users':
        require(home.name.casefold().encode() not in blob.lower(),path)
    info=tarfile.TarInfo(path)
    info.size=len(blob)
    tar.addfile(info,io.BytesIO(blob))
def pack(root,dest,names):
    root=Path(root)
    with gzip.GzipFile(filename=str(dest),mode='wb',mtime=0) as stream,tarfile.open(fileobj=stream,mode='w') as archive:
        for name in names:
            d=root/'data/results'/name
            raw=(d/'schedule.json').read_bytes()
            spec=json.loads(raw)
            require((d/'complete').read_text().strip()==digest(raw),'incomplete '+name)
            for f in ['complete','schedule.json']+[f'{i:04d}.json' for i in range(len(spec['queue']))]:
                add(archive,'results/'+name+'/'+f,(d/f).read_bytes())
            input_name={'ksmoke':'statstime','ncheck':'statstime'}.get(name,name)
            for k,h in sorted(spec['sql'].items()):
                body=(root/'jobs'/input_name/k).read_bytes()
                require(digest(body)==h,(name,k))
                add(archive,'sql/'+name+'/'+k,body)
            for k,h in spec['code'].items():
                base=Path(__file__).resolve().parents[1]
                file={'trial.py':base/'trial.py','driver.py':base/'budget/driver.py','run_signal.py':base/'signal/run_signal.py'}[k]
                require(digest(file.read_bytes())==h,k)
            for b,h in spec['patches'].items():
                if b=='project':continue # auxiliary manifest item required by the existing runner
                file=Path('patches')/(b+'.patch')
                require(digest(file.read_bytes())==h,b)
if __name__=='__main__':pack(sys.argv[1],sys.argv[2],sys.argv[3:])
