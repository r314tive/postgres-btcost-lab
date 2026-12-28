"""Train only on ktrain. Support is counted per history, not per query."""
import math, json, statistics, sys
from pathlib import Path
from evidence import read,require

THRESHOLD=6000
def cell(u,v):
    if u<384 or v<1:return None
    return (int(u>=640)+int(u>=896),int(v>=17)+int(v>=129))

def lower(w,n):
    if n<8:return 0
    z=1.959963984540054
    p=w/n
    return math.floor(10000*(p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n))

def fit(root,partial=False):
    spec,obs=read(root,'ktrain',partial=partial)
    require(spec['reps']==2 and len(spec['sql'])==81 and set(spec['builds'])=={'native','kpilot'},'not training schedule')
    cells={(i,j):[] for i in range(3) for j in range(3)}
    for c in sorted({c for c,r,k in obs}):
        rows=[obs.get((c,r,7),{}) for r in range(2)]
        if partial and any(len(x)!=2 for x in rows):continue
        pairs={(x['kpilot']['plan']['First TIDs'],x['kpilot']['plan']['V TIDs']) for x in rows}
        require(len(pairs)==1,(c,pairs))
        u,v=pairs.pop()
        require(all(x['kpilot']['path']=='V' and x['native']['path']=='U' for x in rows),c)
        a,b=[statistics.mean(x[build]['us'] for x in rows) for build in ('native','kpilot')]
        cells[cell(u,v)].append(dict(case=c,u=u,v=v,native=a,pilot=b,win=b<0.95*a))
    grid=[[0]*3 for _ in range(3)]
    groups=[]
    for (i,j),items in cells.items():
        n=len(items)
        wins=sum(item['win'] for item in items)
        score=lower(wins,n)
        grid[i][j]=score
        groups.append(dict(row=i,col=j,n=n,wins=wins,bp=score,items=items))
    return dict(threshold=THRESHOLD,grid=grid,groups=groups)

def header(model):
    table=',\n    '.join('{'+', '.join(map(str,row))+'}' for row in model['grid'])
    return '''/* Generated offline by fit.py on the training set only. */
#define K_THRESHOLD %d
static const int k_table[3][3] = {
    %s
};
static inline int k_row(int n)
{
    return (n >= 640) + (n >= 896);
}
static inline bool k_worth_probe(int n)
{
    const int *row = k_table[k_row(n)];
    return n >= 384 && (row[0] >= K_THRESHOLD || row[1] >= K_THRESHOLD ||
                        row[2] >= K_THRESHOLD);
}
static inline int k_score(int u, int v)
{
    return k_table[k_row(u)][(v >= 17) + (v >= 129)];
}
'''%(model['threshold'],table)
if __name__=='__main__':
    m=fit(sys.argv[1])
    print(m['grid'])
    Path('model.json').write_bytes((json.dumps(m,indent=1)+'\n').encode())
    Path('model.h').write_bytes(header(m).encode())
