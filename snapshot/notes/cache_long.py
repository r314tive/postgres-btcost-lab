"""Long-lived prepared statements. Forced references measure B, not 100-call timings."""
import sys
import types
from collections import Counter, defaultdict
from fractions import Fraction

if __package__:
    from . import cache_all as a
else:
    import cache_all as a

t, c = a.t, a.c
PREFIX = 'cache_long'
NAMES = ['base', 'riskall', 'hotgate']
STARTS = ('lead5', 'last5', 'hot', 'cold', 'phases')
KEEP = ('s03', 's09', 's24', 's25')
MORE = ((32, 19600, 1730, 140, 320, 30, 4, .337),
        (32, 22400, 2910, 128, 1000, 80, 1.1, .817))
CONTROLS = 'controls'
REPS = 4


def schedule(label):
    cold = 'RA' * 50
    seq = dict(lead5='P' * 5 + cold[:95], last5=cold[:95] + 'P' * 5,
               hot='P' * 100, cold=cold,
               phases=cold[:25] + 'P' * 25 + cold[25:50] + 'P' * 25,
               controls='PRA' * REPS)
    return seq[label]


def jobs():
    old = list(a.jobs())
    keep = [(tag, p) for tag, p in old if tag[:3] in KEEP]
    assert tuple(tag[:3] for tag, p in keep) == KEEP
    for j, (b, n, d, k, w, h, rpc, seed) in enumerate(MORE, 27):
        peak = n * h // 100
        assert peak % k == 0 and n - peak >= d
        cfg = dict(family='skew', n=n, distinct=d, tenants=k, width=w, seed=seed,
                   mode='generic', rpc=rpc, profile='skew', p_peak=h/100,
                   peak_rows=peak, common=peak, rare=1)
        tag = f's{j:02d}-b{b}-w{w}-d{d:04d}-p{h}-skew-g'
        assert all(tag != prev and n != p['setting']['n'] for prev, p in old + keep)
        assert all(n != load[1] for load in c.f.DESIGN)
        keep.append((tag, dict(tag=tag, block=b, setting=cfg, rotation=c.FIXTURES[j % 4])))
    for i, (tag, p) in enumerate(keep):
        j = i % len(NAMES)
        yield tag, dict(p, order=NAMES[j:] + NAMES[:j], series=i)


def _bind(fn, **options):
    # Same statement, snapshot SQL and delta checks, without mutating cachetrial.
    env = dict(vars(c), schedule=schedule, **options)
    return types.FunctionType(fn.__code__, env, fn.__name__)


measure = _bind(c.observations)


def render(p):
    assert all(len(schedule(k)) == 100 for k in STARTS)
    assert Counter(schedule('lead5')) == Counter(schedule('last5'))
    i = p['series'] % len(STARTS)
    starts = STARTS[i:] + STARTS[:i]
    template = dict(p, tag=p['rotation'])
    load, auto, la = _bind(c.render, STARTS=starts, MODES=('auto',))(template)
    other, ref, lr = _bind(c.render, STARTS=(CONTROLS,), MODES=c.MODES[1:])(template)
    pre, marker, auto = auto.partition('SET plan_cache_mode = ')
    check, marker2, ref = ref.partition('SET plan_cache_mode = ')
    assert load == other and pre == check and marker and marker == marker2
    assert len(la) == 5 * 201 and len(lr) == 2 * (1 + 6 * REPS)
    # Alternate which arm goes first. Each history has its own PREPARE.
    if p['series'] % 2:
        return load, pre + marker + ref + marker + auto, lr + la
    return load, pre + marker + auto + marker + ref, la + lr


def summarize(x):
    """Keep raw timing and chosen path per EXECUTE, expand only forced B."""
    groups = defaultdict(list)
    for r in measure(x):
        groups[r['v'], r['mode'], r['start']].append(r)
    assert len(groups) == len(NAMES) * (len(STARTS) + 2)
    report = {}
    for v in NAMES:
        refs = {}
        for mode in c.MODES[1:]:
            controls = groups[v, mode, CONTROLS]
            assert len(controls) == 3 * REPS
            for key in c.KEYS.values():
                rows = [r for r in controls if r['key'] == key]
                assert len(rows) == REPS
                assert len({(r['b'], r['cost'], r['path']) for r in rows}) == 1
                refs[mode, key] = rows[0]
        for start in STARTS:
            rows = groups[v, 'auto', start]
            assert [r['pos'] for r in rows] == list(range(1, 101))
            forced = {m: sum(refs[m, r['key']]['b'] for r in rows) for m in c.MODES[1:]}
            for actual in rows:
                target = refs['force_' + actual['chosen'] + '_plan', actual['key']]
                assert all(actual[k] == target[k] for k in ('path', 'cost', 'b')), (start, actual)
            report[v, start] = dict(
                rows=rows, B=sum(r['b'] for r in rows),
                custom_B=forced[c.MODES[1]], generic_B=forced[c.MODES[2]],
                generic=rows[-1]['generic'], custom=rows[-1]['custom'],
                first_generic=next((r['pos'] for r in rows if r['chosen'] == 'generic'), None),
                quarter_B=[sum(r['b'] for r in rows[i:i+25]) for i in range(0, 100, 25)],
                planning_ms=sum(r['planning_ms'] for r in rows),
                execution_ms=sum(r['execution_ms'] for r in rows))
        for field in ('custom_B', 'generic_B'):
            assert report[v, 'lead5'][field] == report[v, 'last5'][field]
    return report


def cases():
    for tag, x in t.cases(PREFIX, jobs, render):
        yield tag, x, summarize(x)


def audit():
    values = [(tag[:3], z) for tag, x, z in cases()]
    for label in STARTS + ('total',):
        for v in NAMES:
            pairs = [(tag, start, z[v, start], z['base', start])
                     for tag, z in values for start in STARTS if label in ('total', start)]
            total = {field: round(sum(row[field] for _, _, row, _ in pairs), 3)
                     for field in ('B', 'custom_B', 'generic_B', 'generic', 'planning_ms', 'execution_ms')}
            worst = max((Fraction(row['B'], old['B']), tag, s)
                        for tag, s, row, old in pairs)
            print(label, v, total, 'max vs base', worst, 'first generic',
                  [row['first_generic'] for _, _, row, _ in pairs])


if __name__ == '__main__':
    if '--guest' in sys.argv:
        t.guest(jobs, render)
    else:
        audit()
