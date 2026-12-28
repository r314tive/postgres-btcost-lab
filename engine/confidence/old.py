"""Replay old clean/dirty-key counterexamples with unchanged first-query SQL."""
import hashlib,sys
from pathlib import Path
import cases
w=cases.w
def old():
    sql=w.race()
    sql.update(w.twins((("matched",967),("silent",1061),("short",513))))
    import importlib.util
    p=Path(__file__).resolve().parents[1]/'dispatch/holdout.py'
    s=importlib.util.spec_from_file_location('old_holdout',p)
    m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    sql.update(m.traps())
    return sql
def write(sql,d):
    d=Path(d)
    d.mkdir(exist_ok=True,parents=True)
    records=[]
    for f,body in sorted(sql.items()):
        (d/f).write_bytes(body)
        records.append(hashlib.sha256(body).hexdigest()+'  '+f+'\n')
    (d/'SHA256SUMS').write_bytes(''.join(records).encode())
if __name__=='__main__':
    write(old(),sys.argv[1])
