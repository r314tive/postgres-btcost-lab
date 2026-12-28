"""Deterministic train/test histories for a two-index point query."""
from pathlib import Path
import hashlib, json, random, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dispatch'))
import timing
sys.path.insert(0,str(Path(__file__).resolve().parent))
w = timing.workloads
base = w.concurrent("between",7,967).decode()
other = w.concurrent("between",6,967).decode()

def make(n, copies, state='fresh', tenant_count=1, key=7, lifecycle=False):
    """1+copies rows match ver=7, unique code. Other sessions see old version."""
    assert 0<=copies<1988 and key in (6,7)
    t = base if key==7 else other
    t = w.once(t,'1..967 LOOP',f'1..{n} LOOP')
    t = w.once(t,' ELSE 4999+i END;', " ELSE 4999+i END AND code='account-code-with-long-name-%040d';"%key)
    # Permute the rows 12..1999 without touching either lookup key or key 9.
    pred = f"i BETWEEN 12 AND 1999 AND mod((i-12)*719,1988)<{copies}"
    if tenant_count>1:
        t = w.once(t,"SELECT 1, 'account-code",f"SELECT CASE WHEN i<12 THEN 1 ELSE 1+mod(i,{tenant_count}) END, 'account-code")
    if state=='fresh':
        t = w.once(t,"lpad(i::text, 40, '0'), i, 'x'", "lpad(i::text, 40, '0'), CASE WHEN "+pred+" THEN 7 ELSE i END, 'x'")
    elif state in ('stale','refresh'):
        update = 'UPDATE acct SET ver=7 WHERE '+pred.replace('i BETWEEN','ver BETWEEN').replace('(i-12)','(ver-12)')+';\n'
        if state=='refresh':
            update+='ANALYZE acct;\n'
        t=w.once(t,'SET application_name',update+'SET application_name')
    else:
        raise ValueError(state)
    timed = timing.BLOCK
    if lifecycle:
        timed += (Path(__file__).parent/'lifecycle.sql').read_text(encoding='utf8')
    return t.replace(w.END,timed+w.END,1).encode()

def train():
    rng=random.Random(582199)
    cases={}
    used={723,967,1061,513,1199}
    for lo,hi in ((385,638),(641,892),(898,1225)):
        for copies in [[0,0,1,2,3,5,8,11,15],
                       [17,25,32,49,60,79,99,112,126],
                       [130,154,179,210,264,297,355,442,518]]:
            for i,c in enumerate(copies):
                n=rng.randint(lo,hi)
                while n in used: n=rng.randint(lo,hi)
                used.add(n)
                cases[f't{len(cases):03}']=(n,c,'stale' if c and i%3==1 else 'fresh',1,7)
    return cases

def write(cases,p,lifecycle=False):
    p=Path(p)
    p.mkdir(exist_ok=True,parents=True)
    records=[]
    for name,args in sorted(cases.items()):
        blob=make(*args,lifecycle=lifecycle)
        f=p/(name+'-pinned-live.sql')
        if f.exists() and f.read_bytes()!=blob:raise ValueError(f)
        f.write_bytes(blob)
        records.append(hashlib.sha256(blob).hexdigest()+'  '+f.name+'\n')
    (p/'SHA256SUMS').write_bytes(''.join(records).encode())
    (Path(__file__).parent/(p.name+'.json')).write_bytes((json.dumps(cases,sort_keys=True,indent=1)+'\n').encode())
if __name__=='__main__':
    write(train(),sys.argv[1])
