"""Reconstruct the physical leaf order from pageinspect and match nbtree traces."""
from pathlib import Path
import sys,csv,json
from evidence import require,route,cost

def generate(folder):
    import cases,old,audit
    folder=Path(folder)
    extras=Path('leaves.sql').read_text()
    items={}
    for stage,shortnames in [('ksparse',['d20k1','e20k16','f20k128','g20k1024','h20k4096','i20kfresh']),
                              ('kpair',['single','multiple']),('klimitchecks',['late','decoy'])]:
        for c in shortnames:
            name=c+'-pinned-live.sql'
            query=(folder/stage/name).read_text()
            query=query.replace(cases.timing.BLOCK,'').replace(Path('lifecycle.sql').read_text(),'')
            query=cases.w.once(query,'\\echo STEP readstate',audit.inspect+'\n'+extras+'\n\\echo STEP readstate')
            items[name]=query.encode()
    old.write(items,folder/'kleaves')

def chain(pages,expected):
    require(len(pages)==expected,'page count')
    idx={row[0]:row[1:] for row in pages}
    left=[n for n,(prev,*_) in idx.items() if not prev]
    require(len(idx)==len(pages) and len(left)==1,'first leaf')
    n=left[0]
    byrank=[]
    while n:
        require(n in idx and n not in byrank,'cycle')
        prev,right=idx[n][:2]
        require(prev==(byrank[-1] if byrank else 0),'reciprocal links')
        byrank.append(n)
        n=right
    require(len(byrank)==expected,'unvisited leaf')
    return byrank
def analyze(root,out,stage='kleaves'):
    require(stage in ('kleaves','kpristine'),stage)
    name='leaves' if stage=='kleaves' else 'pristine-leaves'
    d=Path(root)/'results'/stage
    schedule=json.loads((d/'schedule.json').read_bytes())
    grouped={}
    rows=[]
    for i,(c,a,b,q) in enumerate(schedule['queue']):
        x=json.loads((d/f'{i:04d}.json').read_bytes())
        steps=x['catalog']['steps']
        truth=steps['truth']
        n=steps['pages']['acct_ver']['leaf_pages']
        require(n==steps['pages']['acct_ver']['items']['leaves'],c)
        layout=chain(steps['leaves'],n)
        p=x['plans']['hot']['Plan']
        seq=[int(z) for z in p.get('V leaf sequence','').split(',') if z]
        require(len(seq)==p.get('V leaf visits',0) and all(j in layout for j in seq),'incomplete trace')
        ranks=[layout.index(j)+1 for j in seq]
        firsts=p.get('V primitive starts',0)
        hops=p.get('V lateral moves',0)
        checks=p.get('V key tests',0)
        if b=='kmapcap':
            require(firsts+hops<=4 and (p.get('Decision')!='V work limit' or route(p)=='U'),c)
        slots=sum(z[3]+z[4] for z in steps['leaves'])
        marked=sum(z[4] for z in steps['leaves'])
        brief=steps['pages']['acct_ver']
        require(slots-(n-1)==brief['items']['entries'],(c,slots,n,brief))
        row=dict(case=c,build=b,rows=truth['rows'],prefixes=truth['prefixes'],matches=truth['v7'],
                 leaves=n,density=brief['density'],marked_at_survey=marked,check_items_marked=brief['items']['dead_entries'],
                 physical_tids=brief['items']['physical_tids'],free_bytes=sum(z[5] for z in steps['leaves']),
                 starts=firsts,hops=hops,leaf_visits=len(seq),distinct_leaves=len(set(seq)),
                 tests=checks,first_v=p.get('V TIDs',-1),cost_v=p.get('Switch B',0),root_b=cost(p),
                 decision=p.get('Decision','unwrapped'),path=route(p))
        rows.append(row)
        e=grouped.setdefault(c,{'order':layout,'profiles':{}})
        require(e['order']==layout,c+' different layout')
        e['profiles'][b]=dict(**row,sequence=seq,ranks=ranks)
    for c,group in grouped.items():
        p=group['profiles']
        require(set(p)=={'kmap','kmapcap'},c)
        before=p['kmap']['sequence']
        after=p['kmapcap']['sequence']
        require(before[:len(after)]==after,c+' prefix mismatch')
    out=Path(out)
    with (out/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(sorted(rows,key=lambda x:(x['case'],x['build'])))
    (out/(name+'.json')).write_bytes((json.dumps(grouped,indent=1,sort_keys=True)+'\n').encode())
    return grouped
if __name__=='__main__':
    if len(sys.argv)==2:generate(sys.argv[1])
    else:analyze(*sys.argv[1:])
