import timing,sys,hashlib
from pathlib import Path
w=timing.workloads
p=Path(sys.argv[1])
p.mkdir(exist_ok=True)
data={}
for case in ('rare','popular','stale','neighbor'):
    key=6 if case=='neighbor' else 7
    sql=w.concurrent('between',key,967).decode()
    if case=='popular':
        sql=w.once(sql,"lpad(i::text, 40, '0'), i, 'x'", "lpad(i::text, 40, '0'), CASE WHEN i>=12 AND mod(i,4)=0 THEN 7 ELSE i END, 'x'")
    if case=='stale':
        sql=w.once(sql,"SET application_name", "UPDATE acct SET ver=7 WHERE ver>=12 AND ver<=2000 AND mod(ver,4)=0;\nSET application_name")
    sql=w.once(sql,' ELSE 4999+i END;', " ELSE 4999+i END AND code='account-code-with-long-name-%040d';"%key)
    sql=sql.replace(w.END,timing.BLOCK+w.END,1)
    data[case+'-pinned-live.sql']=sql.encode()
for k,v in data.items(): (p/k).write_bytes(v)
(p/'SHA256SUMS').write_bytes(''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(data.items())).encode())
