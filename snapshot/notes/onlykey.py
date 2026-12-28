"""A single selective predicate. Keep the second index but make it irrelevant."""
from pathlib import Path
import sys,hashlib,gzip,json
ROOT=Path(__file__).resolve().parents[1]
if '--guest' not in sys.argv:
    sys.path.insert(0,str(ROOT))
    sys.path.insert(0,str(ROOT/'notes'))
import counters,versions_sweep,dispersion
original=counters.render
NAMES=['base','bounded','heapwork','livehint']
def jobs():
    for tag,b,p in counters.jobs():
        if p['reader']!='cache' or p['writer']!='native' or p['sample']!='before' or p['op']!='update':continue
        for sample in ['before','after']:
            yield 'only-'+tag.split('-')[1]+'-'+sample,b,dict(p,sample=sample)
    ref=json.loads((ROOT/'summaries/t000019.json').read_bytes())
    for n in (35,78,100,500):
        yield f'only-n{n:03d}-long',8,dict(ref['params'],n=n,updates=11960,op='update',reader='cache',writer='native',sample='after',mode='generic')
def render(p):
    initial=original(p)
    before,probe=initial.split('SET random_page_cost',1)
    probe=probe.replace('bt_probe(text, int)','bt_probe(text)').replace(' AND ver = $2','')
    import re
    probe,n=re.subn(r"(EXECUTE bt_probe\('[^']+'), [0-9]+\)",r'\1)',probe)
    assert n==6 and ' AND ver' not in probe
    probe=probe.replace('DROP INDEX acct_ver;\n','')
    probe=probe.replace('DROP INDEX acct_u;\nSET LOCAL enable_seqscan = off;',
        'SET LOCAL enable_indexscan = off;\nSET LOCAL enable_indexonlyscan = off;\nSET LOCAL enable_bitmapscan = off;')
    probe=probe.replace('_force_ver','_force_seq')
    assert 'DROP INDEX' not in probe
    return before+'SET random_page_cost'+probe
def score(rec):
    import protocol
    rows={}
    for q in ['hot','cold']:
        rows[q]={}
        for v,plans in rec['plans'].items():
            a,u,s=(protocol.measure(plans[q+x]) for x in ('','_force_u','_force_seq'))
            assert u['path']=='acct_u' and s['path']=='Seq Scan' and a['path'] in ('acct_u','Seq Scan')
            assert a['b']==(s if a['path']=='Seq Scan' else u)['b'],(q,v,a,u,s)
            rows[q][v]=dict(a,u=u['b'],seq=s['b'],regret=a['b']/min(u['b'],s['b']))
        assert len({(z['u'],z['seq']) for z in rows[q].values()})==1
    return rows
def audit(versions=NAMES,prefix=''):
    by_v={v:[] for v in versions}
    for tag,b,p in jobs():
        rec=json.loads(gzip.decompress((ROOT/'evidence'/(prefix+tag+'.json.gz')).read_bytes()))
        vs=rec['order']
        assert set(vs)==set(versions) and list(rec['plans'])==vs and rec['params']==p and rec['block']==b
        assert rec['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        a,r=render(p).split('SET random_page_cost',1)
        assert (a,'SET random_page_cost'+r.replace("ROLLBACK PREPARED 'bt_hold';",""))==(rec['setup'],rec['probe'])
        assert rec['pin']==1 and len({json.dumps(x,sort_keys=True) for x in rec['counters'].values()})==1
        z=score(rec)
        for q,x in z.items():
            for v,y in x.items():by_v[v].append((y['regret'],y['b']/x['base']['b'],tag,q))
        print(tag,*[z[q]['base']['u'] for q in ('hot','cold')],z['cold']['base']['seq'],*[z['cold'][v]['b'] for v in versions])
    for v,lst in by_v.items():
        print(v,len(lst),max(lst),'max ratio to base',max(x[1] for x in lst))
if __name__=='__main__':
    if '--guest' in sys.argv:
        counters.render=render
        counters.guest_run()
    else:audit()
