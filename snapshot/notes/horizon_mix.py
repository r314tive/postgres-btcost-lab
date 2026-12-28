"""Offline client-time mixtures for the two completed cold_repeat series.

python -B notes/horizon_mix.py [--hot .5] [--detail]
An observation is one matched (table, build, boot, round, key) tuple.
The four durations were measured in ordered blocks, not simultaneously.
All times below are microseconds. The only inputs are checked archives.
"""
import argparse
from collections import Counter, defaultdict
from statistics import mean, median
from typing import NamedTuple, Optional

if __package__:
    from . import cold_repeat as c
else:
    import cold_repeat as c

C, H = 'cold', 'hot'
PATHS = ('U', 'V', 'Seq')
ARMS = dict(zip(c.ARMS, ('native', *PATHS)))
BUILDS = tuple(c.NAMES)
B = {'t002654': {'U': (3,113), 'V': (5,5), 'Seq': (64,64)},
     't002643': {'U': (3,8), 'V': (5,5), 'Seq': (9,9)}}
WIN = {'t002654': 'V', 't002643': 'Seq'}


class Call(NamedTuple):
    tag: str
    flip: int
    slot: int
    build: str
    j: int
    key: str
    prev: Optional[str]
    us: dict


def load():
    panels = defaultdict(list)
    for tag, x, z, _ in c.cases():
        q = x['params']
        source, flip = q['source'], q['flip']
        assert q['rounds'] == 31 and q['warm'] == 5 and q['plan_reps'] == 8
        assert q['p']['mode'] == ('generic' if source == 't002654' else 'custom')
        for slot, part in enumerate(x['parts']):
            build = part['v']
            # Check all post-first plans. Statistics and buffers from an
            # EXPLAIN run are not attributed to an individual libpq call.
            native = 'U' if build == 'base' else WIN[source]
            for arm, name in ARMS.items():
                action = native if name == 'native' else name
                index = {'U': 'acct_u', 'V': 'acct_ver', 'Seq': 'seq'}[action]
                for key, b in zip((C,H), B[source][action]):
                    plans = z[slot,arm,key,'plan']
                    assert len(plans) == 8
                    assert all((path, blocks) == (index, b) for path,blocks,*_ in plans[1:])
            trace = {name: {} for name in ARMS.values()}
            for (typ,arm,k,j), doc in zip(x['labels'], part['plans'], strict=True):
                if typ == 'plan' and j > 0:
                    route = native if arm == 'native' else ARMS[arm]
                    root = 'Seq Scan' if route == 'Seq' else (
                        'Bitmap Heap Scan' if source == 't002654' else 'Index Scan')
                    assert doc['Plan']['Node Type'] == root
                if typ == 'wire':
                    d = trace[ARMS[arm]]
                    assert (j,k) not in d and doc['Plan']['n'] == 1
                    d[j,k] = doc['Plan']['ns']/1000
            keys = [(j,k) for j in range(-5,31)
                    for k in ((C,H) if (j+flip)%2 else (H,C))]
            assert all(list(d) == keys for d in trace.values())
            prev = None
            for pos, (j,key) in enumerate(keys):
                if pos:
                    assert (key == prev) == (pos%2 == 0)
                us = {name: d[j,key] for name,d in trace.items()}
                panels[source].append(Call(tag,flip,slot,build,j,key,prev,us))
                prev = key
    assert set(panels) == set(B)
    for rows in panels.values():
        assert len(rows) == 6*6*72 and len({r.tag for r in rows}) == 6
        counts = Counter((r.prev,r.key) for r in rows if r.j >= 0)
        assert counts == {(a,b):558 for a in (C,H) for b in (C,H)}
    return panels


def group(rows, by):
    parts = defaultdict(list)
    for r in rows:
        parts[by(r)].append(r)
    return list(parts.values())


def matrix(rows, native=False, stat=mean):
    """Cold and hot means. For native, pair builds by table, half, j and key."""
    vals = defaultdict(list)
    if native:
        matched = defaultdict(dict)
        for r in rows:
            cell = matched[r.tag, r.slot//3, r.j, r.key]
            assert r.build not in cell
            cell[r.build] = r.us['native']
        for (*_,k), cell in matched.items():
            assert set(cell) == set(BUILDS)
            for name in BUILDS:
                vals[name,k].append(cell[name])
    else:
        for r in rows:
            for name in PATHS:
                vals[name,r.key].append(r.us[name])
    return {name: tuple(stat(vals[name,k]) for k in (C,H))
            for name in (BUILDS if native else PATHS)}


def mix(pair, p):
    cold, hot = pair
    return cold + (hot-cold)*p


def gap(table, a, b):
    return tuple(x-y for x,y in zip(table[a], table[b]))


def cross(delta):
    c0, h0 = delta
    return c0/(c0-h0) if c0*h0 < 0 else None


def runs(rows, native=False):
    """Order CC, CH, HC, HH, with the older observation first."""
    same = matrix([r for r in rows if r.prev == r.key], native)
    diff = matrix([r for r in rows if r.prev != r.key], native)
    return {a: (same[a][0], diff[a][1], diff[a][0], same[a][1]) for a in same}


def steady(times, p, q):
    cc, ch, hc, hh = times
    return (1-p-q)*cc + q*(ch+hc) + (p-q)*hh


def safe_interval(panels, winner, with_runs=False):
    """No losses in any given paired stratum, in this finite matrix.

    For a stationary binary stream: 0 <= q <= min(p,1-p). Against one
    opponent the worst gap is at q=0 or q=min(p,1-p). It is linear on
    each half-interval. Intersect all inequalities on each half, allowing
    empty or disconnected results. This is not a population interval.
    """
    cuts = [(0., .5), (.5, 1.)]
    for m in panels:
        for a in m:
            if a == winner:
                continue
            d = gap(m, a, winner)
            cold, hot = d[0], d[-1]
            middle = (cold + hot)/2
            if with_runs:
                middle = min(middle, (d[1] + d[2])/2)
            for i,(y,z) in enumerate(((cold,middle), (middle,hot))):
                if min(y,z) >= 0:
                    continue
                lo, hi = cuts[i]
                if max(y,z) < 0:
                    cuts[i] = (1.,0.)
                    continue
                boundary = (i + y/(y-z))/2
                cuts[i] = (max(lo,boundary),hi) if y<0 else (lo,min(hi,boundary))
    (l0,h0), (l1,h1) = cuts
    if h0 == l1:
        return l0,h1
    intervals = [x for x in cuts if x[0]<=x[1]]
    if len(intervals) == 1:
        return intervals[0]
    return intervals or None


def fmt(values):
    return ' '.join(f'{x:.4f}' for x in values)


def show(label, tables):
    print(label, ' | '.join(k+' '+fmt(pair) for k,pair in tables.items()))


def report(source, rows, p, detail=False):
    w = [r for r in rows if r.j >= 0]
    by_tag = group(w, lambda r:r.tag)
    by_build = group(w, lambda r:(r.tag,r.build))
    by_boot = group(w, lambda r:(r.tag,r.slot))
    M, N, T = matrix(w), matrix(w, True), runs(w)
    win = WIN[source]
    print('\n'+source, 'cold / hot, mean us. B separate.')
    show('B', B[source])
    show('forced', M)
    show('forced median', matrix(w, stat=median))
    show('native', N)
    show('transition CC CH HC HH', T)
    for a in PATHS:
        assert abs(steady(T[a],.5,.25)-mix(M[a],.5)) < 1e-8
    for name, m in [('B', B[source]), ('client', M)]:
        print(name, 'pairwise crossovers (not necessarily winners)',
              {(a,b):cross(gap(m,a,b)) for i,a in enumerate(PATHS) for b in PATHS[i+1:]})
    print('p =', p)
    for label, m in [('B', B[source]), ('client', M), ('native', N)]:
        print(label, {a:round(mix(v,p),5) for a,v in m.items()})
    split = mix((M['U'][0], M['V'][1]),p)
    print('U on cold, V on hot and excess over best fixed', split,
          split - min(mix(pair,p) for pair in M.values()))
    print('fraction of client time on hot',
          {a:round(p*t[1]/mix(t,p),5) for a,t in M.items()})
    rival = 'U' if win == 'V' else 'V'
    cc,ch,hc,hh = gap(T,rival,win)
    print(rival+'-'+win, 'coefficients 1,p,q', fmt([cc,hh-cc,ch+hc-cc-hh]))
    for label,q in [('low switch',0.), ('iid',p*(1-p)), ('high switch',min(p,1-p))]:
        print(label, {a: round(steady(v,p,q),5) for a,v in T.items()})
    for label, parts in [('load',by_tag), ('load*build',by_build), ('boot',by_boot)]:
        cells = [matrix(r) for r in parts]
        print(label,'strata',len(cells),'common interval',win,safe_interval(cells,win))
        for a in PATHS:
            if a == win:
                continue
            ds = [gap(m,a,win) for m in cells]
            print(label,a+'-'+win,'positive c/h/equal',
                  [sum(mix(d,x)>0 for d in ds) for x in (0,1,.5)],
                  'range c,h',fmt((min(d[0] for d in ds), max(d[0] for d in ds),
                                    min(d[1] for d in ds), max(d[1] for d in ds))))
    print('intervals under the one-step model, all admissible q, pooled', safe_interval([T],win,True),
          'all six',safe_interval([runs(r) for r in by_tag],win,True))
    for r in by_tag:
        f, n, u = matrix(r), matrix(r,True), runs(r)
        print(r[0].tag,rival+'-'+win,fmt(gap(f,rival,win)), 'by transition',fmt(gap(u,rival,win)),
              'native base-btmiss',fmt(gap(n,'base','btmiss')))
    for name, filt in [('flip',lambda r:r.flip), ('half',lambda r:r.slot//3),
                       ('version',lambda r:r.build), ('pair parity',lambda r:r.j%2),
                       ('repeat',lambda r:r.prev == r.key),
                       ('start position',lambda r:r.slot)]:
        for r in group(w,filt):
            label = name+' '+str(filt(r[0]))
            if detail or name in ('flip','half','version'):
                show(label, matrix(r))
            if detail and name not in ('version','start position'):
                show(label+' native', matrix(r,True))
            if name == 'flip':
                print(label, 'CC CH HC HH gaps', fmt(gap(runs(r),rival,win)))
    for label, s in [('first 15', [r for r in w if r.j<15]),
                     ('last 15', [r for r in w if r.j>15])]:
        show(label, matrix(s))
        show(label+' native', matrix(s,True))
    for v in ('project','btmiss'):
        ds = [gap(matrix(r,True),'base',v) for r in by_tag]
        print('native base-'+v,'positive c/h/equal',
              [sum(mix(d,x)>0 for d in ds) for x in (0,1,.5)],
              'per-load crossovers',[cross(d) for d in ds])
    for one_step in (False,True):
        tables = []
        for r in by_tag:
            m = runs(r,True) if one_step else matrix(r,True)
            tables.append({a:m[a] for a in ('base','btmiss')})
        print('native btmiss vs base, all loads', 'one-step' if one_step else 'fixed',
              safe_interval(tables,'btmiss',one_step))
    print('native base minus btmiss',fmt(gap(N,'base','btmiss')),
          'gain %', 100*mix(gap(N,'base','btmiss'),p)/mix(N['base'],p))
    print('native vs matched-path forced, positive means native slower')
    for s in group(w,lambda r:r.build):
        ver = s[0].build
        matched = 'U' if ver == 'base' else win
        print(ver,matched,fmt([mean(r.us['native']-r.us[matched] for r in s if r.key == k)
                              for k in (C,H)]))
    print('Start of libpq (includes archived warm-ups)')
    first = matrix([r for r in rows if r.prev is None])
    show('first call',first)
    print('first U-V intersection', cross(gap(first,'U','V')))
    if detail:
        for r in group(rows,lambda r:r.build):
            show('first '+r[0].build,matrix([x for x in r if x.prev is None]))
    for n in ((1,2,3,4,5,10,36) if detail else (1,2,5,36)):
        s = [r for r in rows if r.j < n-5]
        table = matrix(s)
        print(n,'pairs U V Seq avg',fmt([mean(table[a]) for a in PATHS]),
              'U-V cold/hot',fmt(gap(table,'U','V')))
    if detail:
        for r in by_build:
            show(r[0].tag+' '+r[0].build, matrix(r))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hot', type=float, default=.5)
    parser.add_argument('--detail', action='store_true')
    cfg = parser.parse_args()
    if not 0 <= cfg.hot <= 1:
        parser.error('--hot must be in [0,1]')
    for key, data in sorted(load().items(), reverse=True):
        report(key, data, cfg.hot, cfg.detail)
