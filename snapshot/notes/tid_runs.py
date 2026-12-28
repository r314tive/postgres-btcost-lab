"""Offline sensitivity checks on the 16 tid_plan stress loads only.

Run python -B notes/tid_runs.py. Times are execution microseconds, never
planning or client times. The independent physical comparison unit is a
series of four loads. Seven rounds per load do not replicate the layout.
"""
from collections import defaultdict
from itertools import islice
from statistics import median

if __package__:
    from . import tid_plan as p
else:
    import tid_plan as p


KEYS = range(1, 9)
LOCS = ('one', 'four', 'eight', 'single')
ALL = range(7)
CONTROLS = ('i', 'bi', 'seq')


def loads():
    rows = list(islice(p.cases(), 20))
    assert len(rows) == 20 and all(x['params']['panel']=='witness' for _,x,*_ in rows[:4])
    groups = defaultdict(dict)
    signatures = {}
    for tag, x, z, prices, occ in rows[4:]:
        q = x['params']
        assert q['panel'] in ('tid_grid','tid_tail') and q['reps']==7
        series, loc = q['series'], q['locality']
        assert loc not in groups[series] and q['heap_pages']==occ
        times = {}
        for k in KEYS:
            sig = [q[field][k-1] for field in ('sizes','heap_pages','offsets','anchors','tid_per_page')]
            for a in ('a','ba') + CONTROLS:
                rr = z['off',k,a]
                assert all(not u['reads'] and u['path']==a and u['us']>0 for u in rr)
                times[k,a] = [round(u['us'], 3) for u in rr]
                sig.extend((rr[0]['b'],rr[0]['search']))
            assert signatures.setdefault((series,k),sig)==sig, (tag,k,sig)
        groups[series][loc] = (q, times)
    assert len(groups)==4 and all(tuple(z)==LOCS for z in groups.values())
    return groups


def clock(times, k, arm, span=ALL, scales=None):
    if scales is None:
        scales = [1]*7
    return median(times[k,arm][i]/scales[i] for i in span)


def delta(times, k, span=ALL, scales=None):
    return clock(times,k,'ba',span,scales)-clock(times,k,'a',span,scales)


def factor(times, base, arm='i', rep=None):
    # A common multiplicative time shift is a sensitivity model only.
    ix = ALL if rep is None else [rep]
    return median(clock(times,k,arm,ix)/clock(base,k,arm) for k in KEYS)


def drop_round(times, k):
    """Omit the same round of A and BA within one load."""
    return [delta(times,k,[r for r in ALL if r!=skip]) for skip in ALL]


def diagnostics(groups):
    out = []
    for series, states in groups.items():
        base = states['one'][1]
        q, end = states['single']
        varying = [k for k in KEYS if q['heap_runs'][k-1]>1]
        for loc, (meta, data) in states.items():
            mult = factor(data,base)
            sums = [sum(clock(data,k,a) for k in KEYS) for a in ('a','ba','i','seq')]
            gap = sum(delta(data,k) for k in varying)
            print('load', series, loc, 'A BA I seq', *sums,
                  'scale I',round(mult,4), 'gap/variable',gap,round(gap/mult,2))
        shifts = {a:factor(end,base,a) for a in CONTROLS}
        byround = {loc:[factor(data,base,'i',r) for r in ALL]
                   for loc, (_,data) in states.items()}
        for k in KEYS:
            raw = [delta(data,k) for _,data in states.values()]
            norm = [delta(data,k)/factor(data,base) for _,data in states.values()]
            lower = min(drop_round(end,k)) - max(drop_round(base,k))
            upper = max(drop_round(end,k)) - min(drop_round(base,k))
            if k not in varying:
                print('control drop-round range',series,k,lower,upper)
                print('unchanged R=1', series,k,'BA-A',raw, 'scaled',[round(i,2)for i in norm])
                continue
            row = dict(series=series, k=k, gap=raw[-1]-raw[0], lower=lower, upper=upper)
            for a, scale in shifts.items():
                row['gap_'+a] = raw[-1]/scale - raw[0]
            for a in ('a','ba'):
                row[a] = clock(end,k,a)-clock(base,k,a)
                row[a+'_i'] = clock(end,k,a)/shifts['i']-clock(base,k,a)
            row['ratio_pct'] = 100*((clock(end,k,'ba')/clock(end,k,'a')) /
                                      (clock(base,k,'ba')/clock(base,k,'a')) - 1)
            row['byround'] = (delta(end,k,ALL,byround['single']) -
                              delta(base,k,ALL,byround['one']))
            row['early'] = delta(end,k,range(3))-delta(base,k,range(3))
            row['late'] = delta(end,k,range(4,7))-delta(base,k,range(4,7))
            row['monotone'] = all(a < b for a,b in zip(raw,raw[1:])) or all(
                a > b for a,b in zip(raw,raw[1:]))
            if q['sizes'][k-1] == q['heap_pages'][k-1] == 192:
                print('m=D=192',series,k,'BA-A',raw, 'change raw, scaled, drop-round range',
                      row['gap'],round(row['gap_i'],2),lower,upper)
            out.append(row)
    assert len(out) == 30
    return out


def report(groups):
    rows = diagnostics(groups)
    for series in groups:
        part = [r for r in rows if r['series']==series]
        print('series',series,len(part),'endpoint medians',
              {field:round(median(r[field] for r in part),3)
               for field in ('a','a_i','ba','ba_i','gap','gap_i','byround','ratio_pct')})
    for field in ('a','a_i','ba','ba_i','gap','gap_i','gap_bi','gap_seq','byround','ratio_pct','early','late'):
        vv = [r[field] for r in rows]
        print('endpoint',field,'positive zero negative',sum(v>0 for v in vv),
              vv.count(0),sum(v<0 for v in vv),'min median max median_abs',
              *[round(v,3) for v in (min(vv),median(vv),max(vv),median(map(abs,vv)))])
    print('all 49 omission contrasts preserve positive/negative/touch-or-cross zero',
          sum(r['lower'] > 0 for r in rows), sum(r['upper'] < 0 for r in rows),
          sum(r['lower'] <= 0 <= r['upper'] for r in rows))
    print('strict monotone',[(r['series'],r['k'])for r in rows if r['monotone']])
    sign = [r['early']*r['late'] for r in rows]
    print('split same opposite tie',sum(x>0 for x in sign),sum(x<0 for x in sign),sign.count(0))
    print('drop-series median raw / I scaled')
    for s in groups:
        print(s,*(round(median(r[a] for r in rows if r['series']!=s),3) for a in ('gap','gap_i')))
    values = []
    for series, states in groups.items():
        for loc, (q,times) in states.items():
            for k in KEYS:
                gap = delta(times,k)
                values.append(gap)
                if gap <= 0 or (series=='tid-tail-b32' and k in (7,8)):
                    omit = drop_round(times,k)
                    print('detail',series,loc,k,'A BA',times[k,'a'],times[k,'ba'],
                          'gap',gap,'drop-round',omit)
    print('A faster, BA faster, tie',sum(v>0 for v in values),sum(v<0 for v in values),values.count(0))


if __name__ == '__main__':
    report(loads())
