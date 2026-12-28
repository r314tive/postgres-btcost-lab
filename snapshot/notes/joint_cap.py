"""Ablation: only shrink an independent intersection estimate."""
import sys
if __package__:
    from . import joint_test as s
else:
    import joint_test as s
NAMES=['bmshrink']
def jobs():
    for tag,q in s.jobs():
        if q['suite'] in ('stale','fresh','layout','even','hide','skew','pair','suffix'):
            yield tag,dict(q,order=NAMES)
def cases():
    refs={tag:(x,z)for tag,x,z in s.cases()}
    for tag,x in s.t.cases('joint_cap',jobs,s.render):
        old,z=refs[tag]
        assert old['stats']==x['stats'] and old['probe']==x['probe'] and old['setup']==x['setup']
        obs=s.summary(x)
        for (v,m,k,a),r in obs.items():
            ref=z['bmjoint',m,k,a]
            assert r['b']==ref['prices'][r['path']],(tag,v,m,k,a,r)
            assert [l[1:]for l in r['trace']]==[l[1:]for l in ref['trace']]
            assert {tuple(w[:5])for w in ref['joint']}=={tuple(w[:5])for w in r['joint']}
            r.update(best=ref['best'],prices=ref['prices'],before=ref['before'],uncapped=ref)
        yield tag,x,obs
if __name__=='__main__':
    if '--guest'in sys.argv:s.guest(jobs,s.render)
    else:s.report(list(cases()))
