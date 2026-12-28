"""Reconstruct auto from independent forced arms. No PostgreSQL required."""
from collections import defaultdict, Counter
from fractions import Fraction as F

if __package__:
    from . import cachetrial as c
else:
    import cachetrial as c


def replay(custom, generic, surcharge=5):
    """Return predictions and signed margins without seeing auto counters."""
    total, n = F(0), 0
    for i, (a, b) in enumerate(zip(custom, generic), 1):
        assert i == a['pos'] == b['pos'] and a['key'] == b['key']
        margin = total / n + surcharge - F(str(b['cost'])) if n >= 5 else None
        if margin is not None and margin > 0:
            yield b, margin
        else:
            total += F(str(a['cost']))
            n += 1
            yield a, margin


def shape(plan):
    keys = ('Node Type', 'Index Name', 'Relation Name', 'Scan Direction',
            'Index Cond', 'Filter', 'Recheck Cond')
    return tuple(plan.get(k) for k in keys), tuple(map(shape, plan.get('Plans', [])))


def run():
    if not __debug__:
        raise RuntimeError('run without -O')
    sums, times, count = Counter(), Counter(), Counter()
    gaps, tags = [], []
    for tag, x, data in c.cases():
        name = tag[:3]
        tags.append(name)
        groups = defaultdict(list)
        plans = {(part['v'], mode, start, pos): shape(doc['Plan'])
                 for part in x['parts']
                 for (kind, mode, start, pos, _), doc in zip(x['labels'], part['plans'])
                 if kind == 'execution'}
        for r in c.observations(x):
            v, m, start = r['v'], r['mode'], r['start']
            r['shape'] = plans[v, m, start, r['pos']]
            groups[v, m, start].append(r)
            sums[v, m] += r['b']
            times[v, m] += r['planning_ms']
        for v in c.NAMES:
            starts, bs, prices = [], [], set()
            for start in c.STARTS:
                auto, custom, generic = (groups[v, m, start] for m in c.MODES)
                assert len(auto) == len(custom) == len(generic) == 21
                assert len({r['cost'] for r in generic}) == 1
                prices.update((r['key'], r['cost'], generic[0]['cost']) for r in custom)
                prediction = list(replay(custom, generic))
                nofee = list(replay(custom, generic, 0))
                for actual, (pred, gap), (zero, _) in zip(auto, prediction, nofee):
                    loc = (name, v, start, actual['pos'])
                    for field in ('key', 'chosen', 'path', 'shape', 'cost', 'b'):
                        assert actual[field] == pred[field], (loc, field)
                    count[pred['chosen']] += 1
                    count['no surcharge errors'] += pred['chosen'] != zero['chosen']
                    if gap is not None:
                        gaps.append((abs(gap), loc))
                z = data[v, 'auto', start]
                starts.append(z['first_generic'] or '-')
                bs.append(z['B'])
                if name in ('s08', 's09') and v != 'base':
                    base_c, base_g = (groups['base', m, start] for m in c.MODES[1:])
                    for old, new in zip(base_c + base_g, custom + generic):
                        assert all(old[k] == new[k] for k in ('key', 'shape', 'b'))
                    assert [r['cost'] for r in base_c] == [r['cost'] for r in custom]
                    changed = [dict(old, cost=new['cost']) for old, new in zip(base_g, generic)]
                    for (r, _), a, old in zip(replay(base_c, changed), auto, groups['base', 'auto', start]):
                        assert (r['chosen'], r['b']) == (a['chosen'], a['b'])
                        count[name, v, 'switched'] += r['chosen'] != old['chosen']
                        count[name, v, 'B saved'] += old['b'] - r['b']
            a, b = (groups[v, 'auto', s] for s in ('PPRRA', 'ARRPP'))
            for field in ('key', 'chosen', 'cost', 'b', 'shape'):
                assert Counter(r[field] for r in a[:5]) == Counter(r[field] for r in b[:5])
                assert [r[field] for r in a[5:]] == [r[field] for r in b[5:]]
            print(name, v, starts, bs, sum(bs), sorted(prices))
    assert sorted(tags) == sorted(c.FIXTURES)
    assert count['custom'] + count['generic'] == 1260 and len(gaps) == 960
    print('min absolute margin', min(gaps), 'ambiguous', sum(g <= F(1, 100) for g, _ in gaps))
    assert min(gaps)[0] > F(1, 100)
    print(dict(count))
    for key in sorted(sums):
        print(*key, 'B', sums[key], 'Planning Time total ms', round(times[key], 3))


if __name__ == '__main__':
    run()
