from pathlib import Path
import tarfile,sys,json,hashlib,re
root=Path(sys.argv[1])
with tarfile.open('runs.tar.gz','w:gz') as tar:
 for name in ['original','probe','reference','unseen','matched','statstime','statscheck']:
    src=root/'data/results'/name
    assert (src/'complete').is_file()
    spec=json.loads((src/'schedule.json').read_bytes())
    for file in sorted(src.iterdir()):
        assert re.fullmatch(r'(complete|schedule[.]json|[0-9]{4}[.]json)',file.name)
        assert not re.search(rb'password|/home/|@|[A-Za-z]:\\',file.read_bytes(),re.I)
        tar.add(file,'results/'+name+'/'+file.name)
    for k,h in spec['sql'].items():
        sql=root/'jobs'/({'probe':'original','reference':'unseen'}.get(name,name))/k
        assert hashlib.sha256(sql.read_bytes()).hexdigest()==h
        tar.add(sql,'sql/'+name+'/'+k)
