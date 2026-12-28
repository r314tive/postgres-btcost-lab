"""Seven preselected contrasts outside the runner's search and holdout.

From work/next run python -B -m notes.prefix_stress for a local SQL check.
jobs() yields (tag, {"block": b, "params": {...}}). The host supplies the
binary order. Tags and expected multiplicities stay out of job parameters.
"""
# name, block, n, D, width, rpc, vacuum, extra, seed, axis, low, high.
# All sorted contrasts use the same generator order for both arms. "rare"
# alone has a fresh random layout and never uses a training quarter.
DESIGN = (
    ('seam', 8, 12104, 7, 1020, 4, True, False, .142731, 'n', 12104, 12105),
    ('one', 32, 19361, 1, 960, 4, True, False, .245862, 'distinct', 1, 2),
    ('mode', 8, 36117, 47, 978, 1.1, False, False, .346295, 'mode', 'custom', 'generic'),
    ('width', 32, 22511, 37, 1020, 4, True, False, .438127, 'width', 1020, 1021),
    ('slots', 8, 24123, 401, 987, 4, True, False, .519283, 'distinct', 401, 402),
    ('refresh', 8, 19963, 13, 972, 1.1, False, True, .614293, 'stats', 'stale', 'default'),
    ('rare', 32, 16231, 3, 1098, 4, True, True, .717635, 'distinct', 3, 16231),
)


def jobs():
    for name, b, n, d, w, rpc, vacuum, extra, seed, axis, lo, hi in DESIGN:
        for i, setting in enumerate((lo, hi)):
            p = dict(family='wide', n=n, distinct=d, seed=seed, width=w,
                     layout='random' if name == 'rare' else 'sorted',
                     stats='default' if name == 'rare' else 'stale',
                     mode='custom', rpc=rpc, vacuum=vacuum, extra=extra)
            p[axis] = setting
            yield f'prefix-{name}-{i}', dict(block=b, params=p)


def shape(p):
    """Return target residue, final m, analyzed rows, groups, hits, last size.

    Counts are logical data properties. They do not predict the contents of
    pg_statistic for values discarded by the analyzer's width check.
    """
    n, d = p['n'], p['distinct']
    key = min(n, 12345) % d
    q, rem = divmod(n, d)
    sizes = [q + int(0 < j <= rem) for j in range(d)]
    assert sum(sizes) == n
    seen = n//4 if p['stats'] == 'stale' else n
    assert seen <= 30000 and (seen == n or p['layout'] == 'sorted')
    sample = []
    left = seen
    for m in sizes:
        if not left:
            break
        sample.append(min(left, m))
        left -= sample[-1]
    return (key, sizes[key], seen, len(sample),
            sample[key] if key < len(sample) else 0, sample[-1])


def verify():
    """Validate design, exact counts and emitted CASE names, without PG."""
    import wide_sweep
    import re
    from collections import Counter
    cases = dict(jobs())
    assert len(cases) == 14
    for name, *_, axis, lo, hi in DESIGN:
        a, b = [cases[f'prefix-{name}-{j}'] for j in (0, 1)]
        assert set(a) == set(b) == {'params', 'block'} and a['block'] == b['block']
        x, y = a['params'], b['params']
        assert {k for k in x if x[k] != y[k]} == {axis}
        assert (x[axis], y[axis]) == (lo, hi)
    # In the C locale the fixed-width digit prefix of "a" sorts as i%D.
    # Repeating the 32-byte digest in "c" leaves its order unchanged.
    from hashlib import md5
    def digest(s):
        return md5(s.encode('ascii')).hexdigest()
    bkey = ['B'+str(j)+digest('b'+str(j))*21 for j in range(97)]
    first = []
    for arm, expected in enumerate((3034, 4791)):
        p = cases[f'prefix-seam-{arm}']['params']
        n, d = p['n'], p['distinct']
        ids = sorted(range(1, n+1), key=lambda i: (i%d, bkey[i%97], digest('c'+str(i)), i))
        assert ids.index(min(n, 12345))+1 == expected
        first.append(ids[:n//4])
    assert first[0] == first[1] and len(first[0]) == 3026
    for tag, job in cases.items():
        p = job['params']
        n, d = p['n'], p['distinct']
        key, m, seen, nd, hits, last = shape(p)
        freq = Counter(i % d for i in range(1, n+1))
        trained = Counter(sorted(freq.elements())[:seen])
        assert (freq[key], len(trained), trained[key], trained[max(trained)]) == (m, nd, hits, last)
        sql = wide_sweep.render(p)
        assert f"FROM t WHERE id = {min(n,12345)} " in sql
        assert 'a = $1 AND id = $2' in sql
        names = re.findall(r'^\\echo CASE (\S+)$', sql, re.M)
        want = []
        for family in ('full', 'any1', 'prefix'):
            idx = ['t_u','t_x'] + (['t_a'] if p['extra'] else [])
            if family == 'prefix':
                idx.append('t_by_id')
            want += [family] + [family+'_force_'+i for i in idx]
        assert names == want and sql.count('AS id_checked') == len(want)
        print(tag, job['block'], key, m, seen, nd, hits, last, len(names))


if __name__ == '__main__':
    verify()
