from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1])
p.mkdir(exist_ok=True)
data={}
for case,base in [('refresh','stale'),('rarehold','rare'),('midhot','popular')]:
    sql=(p.parent/'statstime'/f'{base}-pinned-live.sql').read_text()
    if case=='refresh':
        sql=sql.replace('SET application_name','ANALYZE acct;\nSET application_name')
    else:
        sql=sql.replace('1..967 LOOP','1..723 LOOP').replace('mod(i,4)=0','mod(i,12)=0')
    data[case+'-pinned-live.sql']=sql.encode()
for k,v in data.items(): (p/k).write_bytes(v)
(p/'SHA256SUMS').write_bytes(''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(data.items())).encode())
