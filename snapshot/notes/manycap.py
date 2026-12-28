"""Replay manykeys with the bounded catalog output of widecap ANALYZE."""
import sys,hashlib
if __package__:
    from . import skew,manykeys as m
else:
    import skew,manykeys as m
NAMES=['base','center']
PREFIX='manycap-'
def cases():
    ctrl={tag:(x,z) for tag,x,z in skew.cases(m.NAMES,m.PREFIX,m.jobs,m.render)}
    for tag,x,z in skew.cases(NAMES,PREFIX,m.jobs,m.render):
        y,w=ctrl[tag]
        assert x['physical']==y['physical'] and x['probe']==y['probe']
        meta=x['analyzer']
        log=(skew.ROOT/'checks'/('widecap-8-PASS.txt' if x['block']==8 else 'widecap-32-FAIL.txt')).read_bytes()
        assert meta['version']=='widecap' and meta['patch']==hashlib.sha256((skew.ROOT/'widecap.patch').read_bytes()).hexdigest()
        assert meta['patch'].encode() in log and meta['sha256'].encode() in log
        s={u['attname']:u for u in x['stats']}
        assert s['a']['n_distinct']==s['s']['n_distinct'] and s['a']['correlation']==s['s']['correlation']
        assert len(s['a']['most_common_freqs'] or [])<=15 and (s['a']['histogram_entries'] or 0)<=16
        assert all(u['match'] for q in z.values() for u in q.values())
        yield tag,x,z,y,w
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=m.render
        skew.guest_run(analyzer='widecap')
    else:
        for tag,x,z,y,w in cases():
            print(tag,[(k,[w[k]['base']['b'],w[k]['center']['b'],z[k]['base']['b'],z[k]['center']['b']]) for k in z])
