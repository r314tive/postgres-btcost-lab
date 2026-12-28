"""Follow-up near decisions on which kfast and ksimple disagree. No repeated SQL."""
from pathlib import Path
import json,sys,random
import outcomes,cases,old
def grid():
    rng=random.Random(5820419)
    rows={}
    for i,center in enumerate([418,536,615,699,821,958]):
        for j,copies in enumerate([0,13,57,116]):
            n=center+rng.randint(-14,14)
            z=copies+(rng.randint(-2,2) if copies else 0)
            count=4000 if (i+j)%2==0 else 28000
            updated='fresh' if (i%2+j//2)%2==0 else 'stale'
            rows['u'+str(i+1)+'v'+str(j+1)]=(n,z,updated,1,7,count)
    return rows
def write(dest):
    d=Path(dest)
    matrix=grid()
    sql={k+'-pinned-live.sql':outcomes.make(row) for k,row in matrix.items()}
    old.write(sql,d/'kfrontier')
    Path('kfrontier.json').write_bytes((json.dumps(matrix,indent=1)+'\n').encode())
    # One per U band, two of each V band at most, chosen before obtaining timings.
    selected=['u1v4','u2v1','u3v3','u4v2','u5v4','u6v1']
    wire=Path('wire.sql').read_text()
    old.write({k:w_once.decode().replace(cases.timing.BLOCK+Path('lifecycle.sql').read_text(),wire).encode()
        for k,w_once in sql.items() if k.split('-')[0] in selected},d/'kwireedge')
if __name__=='__main__':write(sys.argv[1])
