"""Common one-database harness for paired timing/empty-result trials."""
from pathlib import Path
import sys,hashlib,gzip,json
ROOT=Path(__file__).resolve().parents[1]
PHYS="""SELECT json_agg(row_to_json(c)) FROM
 (SELECT relname,relfilenode,relpages,relallvisible,reltuples,pg_relation_size(oid) AS bytes
  FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','i') ORDER BY 1)c;"""
STATS="""SELECT json_agg(row_to_json(c)) FROM
 (SELECT attname,avg_width,n_distinct,null_frac,most_common_freqs,correlation,
     cardinality(histogram_bounds) hist FROM pg_stats WHERE schemaname='public' AND tablename='t' ORDER BY 1)c;"""
def parse(raw):
    parts=[]
    decoder=json.JSONDecoder()
    off=0
    while off<len(raw):
        if raw[off].isspace():
            off+=1
            continue
        row,off=decoder.raw_decode(raw,off)
        assert len(row)==1 and 'Plan' in row[0]
        parts.append(row[0])
    return parts
def guest(jobs,render,aux=None):
    raw=Path('guest.py').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    s=raw.decode().split('def measure():')[0]+r'''
p=args['params']
assert dict(jobs())[p['tag']]==p and block==p['block'] and time.time()<DEAD-600
lock=(HOME/'in-use').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
load,probe,labels=render(p)
try:
    setup()
    stop()
    names=list(dict.fromkeys(p['order']))
    rec=dict(params=p,setup=load,probe=probe,labels=labels,physical_query=PHYS,statistics_query=STATS,
             patches={v:build(v) for v in names},parts=[])
    rec['bins']={v:hashlib.sha256((H/'bins'/v).read_bytes()).hexdigest() for v in names}
    start('base')
    discard()
    run(['createdb','trial'])
    sql(load)
    rec['physical']=json.loads(sql(PHYS))
    rec['stats']=json.loads(sql(STATS))
    if aux:
        rec['aux_query']=aux
        rec['aux']=json.loads(sql('SELECT row_to_json(r) FROM ('+aux+') r;'))
    sql('CHECKPOINT;')
    for v in p['order']:
        if time.time()>DEAD-240:raise RuntimeError('deadline')
        start(v)
        raw=sql(probe)
        plans=parse(raw)
        assert len(plans)==len(labels),(len(plans),len(labels))
        assert json.loads(sql(PHYS))==rec['physical']
        assert json.loads(sql(STATS))==rec['stats']
        rec['parts'].append(dict(v=v,plans=plans))
    discard()
finally:
    stop()
print(base64.b64encode(gzip.compress(json.dumps(rec,separators=(',',':')).encode(),mtime=0)).decode())
'''
    exec(compile(s,'guest.py','exec'),dict(__name__='__main__',jobs=jobs,render=render,parse=parse,PHYS=PHYS,STATS=STATS,aux=aux))
def cases(prefix,jobs,render):
    for tag,p in jobs():
        x=json.loads(gzip.decompress((ROOT/'evidence'/(prefix+'-'+tag+'.json.gz')).read_bytes()))
        assert x['params']==p and [r['v'] for r in x['parts']]==p['order']
        assert x['physical_query']==PHYS and x['statistics_query']==STATS
        assert (x['setup'],x['probe'],x['labels'])==render(p)
        assert all(len(q['plans'])==len(x['labels']) for q in x['parts'])
        for v in set(p['order']):
            sig='9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest()
            assert x['patches'][v]==sig
            b=p['block']
            log=ROOT/'checks'/(v+'-'+str(b)+('-PASS.txt' if b==8 else '-FAIL.txt'))
            if log.is_file():assert x['bins'][v].encode() in log.read_bytes(),(tag,v)
        yield tag,x
def nodes(plan):
    yield plan
    for ch in plan.get('Plans',[]):yield from nodes(ch)
def metric(doc):
    t=doc['Plan']
    ns=list(nodes(t))
    bs=sum(t.get(k+' '+j+' Blocks',0) for k in ('Shared','Local') for j in ('Hit','Read'))
    indexes=[n['Index Name'] for n in ns if 'Index Name' in n]
    return (','.join(indexes) or ('seq' if any(n['Node Type']=='Seq Scan' for n in ns) else t['Node Type']),bs,t.get('Actual Rows'))
