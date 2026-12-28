"""Post-freeze diagnostic, same index U for all reads. Only one hot scan
changes method. Test interaction with a pinned or released old XID.
"""
import inspect,sys
if __package__:from . import cold_transition as c
else:import cold_transition as c
s=c.s
t=c.t
NAMES=c.NAMES
def jobs():
    for tag,q in c.jobs():
        for plain in (0,1):
            t=tag+'-i'+str(plain)
            yield t,dict(q,tag=t,plain=plain)
def render(q):
    setup,probe,labels=c.render(q)
    parts=probe.split('\n--SESSION--\n')
    ids=[i for i,piece in enumerate(parts)if piece not in ("ROLLBACK PREPARED 'bt_hold';","BEGIN;ROLLBACK;")]
    assert len(ids)==len(labels)
    for i,(arm,phase,j,k) in enumerate(labels):
        if arm not in ('u','native'):continue
        z=parts[ids[i]]
        if arm=='native':
            z=z.replace('BEGIN;\n','\n'.join(s.start('u'))+'\n')
            labels[i][0]='u'
        plain=phase==2 and j==1 and q['plain']
        stmt='SET LOCAL enable_bitmapscan = off;'if plain else'SET LOCAL enable_indexscan = off;\nSET LOCAL enable_indexonlyscan = off;'
        parts[ids[i]]=z.replace('BEGIN;\n','BEGIN;\n'+stmt+'\n')
    return setup,'\n--SESSION--\n'.join(parts)+'\n',labels
def cases():
    src=inspect.getsource(c.cases).replace("'cold_transition'","'cold_switch'")
    env=dict(vars(c),jobs=jobs,render=render);exec(src,env)
    for tag,x,obs,cat,cc in env['cases']():
        q=x['params']
        assert len(cat)==4 and all(z==cat[0]for z in cat)
        assert len({(z['dead'],z['live'],z['upd'],z['hot'],z['del'])for z in cc})==1
        raw=[d['Plan']for label,d in zip(x['labels'],x['parts'][0]['plans'],strict=True)if label[0]=='u']
        for r,z in zip(obs,raw,strict=True):
            plain=q['plain']and r['phase']==2 and r['j']==1
            r['method']=z['Node Type']
            assert r['method']==('Index Scan'if plain else 'Bitmap Heap Scan'),(tag,r)
            assert r['u'][0]==1 and r['v']==[0,0,0]
            assert r['u'][2]==int(bool(plain))
        yield tag,x,obs,cat,cc
def report(xs):
    for tag,x,obs,cat,cc in xs:
        print(tag,[(r['b'],r['u'][1],r['cost'])for r in obs if r['key']=='hot'and r['phase']==2])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(c.guest),globals());guest()
    else:report(list(cases()))
