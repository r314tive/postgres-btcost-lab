"""Blind, skewed tenant populations for ordinary, visible id matches.

The old sample has 19 equally frequent tenants. The new populations
contain a mixture of small accounts and a few very active accounts.
Each active account is embedded in a different part of tenant order.
The eight workloads are independent. Clustering is balanced by block
size and profile, but its effect is not isolated by a matched pair.

Use first_shared.d.render1(q, fixture(q)) and then jointleaf_plan.keys
on the probe. Ground truth in groups, ranks, slots, starts and steps is
for validating the fixture only. Each id has exactly one visible tuple.
"""
import random
from itertools import accumulate

if __package__:
    from . import first_unseen as u
else:
    import first_unseen as u

p = u.p
NAMES = ['base', 'btphaseboth', 'btmeter']

# Profile, then (tenants, rows, text width) at the two page sizes.
# Final field is a discrete mixture of (cumulative percent, min, max)
# for the small accounts. The remainder is shared by six heavy accounts.
DESIGN = (
    ('trials', (2351, 41351, 104), (2663, 43919, 132),
     ((55, 1, 4), (85, 5, 10), (97, 12, 29), (100, 31, 79))),
    ('shops', (577, 38483, 188), (691, 40531, 240),
     ((30, 4, 18), (80, 19, 43), (98, 44, 80), (100, 90, 210))),
    ('events', (1051, 42317, 162), (1153, 43553, 108),
     ((70, 1, 9), (95, 30, 70), (100, 120, 275))),
    ('teams', (281, 35029, 216), (353, 41687, 174),
     ((30, 2, 15), (65, 20, 63), (90, 64, 143), (100, 144, 260))),
)


def _population(rng, K, n, bands):
    sizes = []
    for _ in range(K):
        x = rng.randrange(100)
        lo, hi = next((lo, hi) for threshold, lo, hi in bands if x < threshold)
        sizes.append(rng.randint(lo, hi))
    weights = [21, 14, 12, 10, 9, 8]
    rng.shuffle(weights)
    m = len(weights)
    heavy = [rng.randrange(i*K//m + 1, (i+1)*K//m - 1) for i in range(m)]
    rest = n - sum(sizes) + sum(sizes[i] for i in heavy)
    for i, weight in zip(heavy, weights):
        sizes[i] = rest*weight//sum(weights)
    sizes[heavy[-1]] += n - sum(sizes)
    assert sum(sizes) == n and min(sizes[i] for i in heavy) > 1051
    return sizes, heavy


def _keys(rng, groups, heavy, L, shift):
    K = len(groups)
    # One residue per tenant. A bounded time window keeps the old
    # integer multiplication 43*code within int4 in the SQL template.
    starts, steps = [], []
    for tenant, amount in enumerate(groups, 1):
        step = rng.randint(1, min(11, 15999//max(1, amount-1)))
        first = rng.randrange(16000-step*(amount-1))
        starts.append(20000 + tenant + K*first)
        steps.append(K*step)
        assert 43*(starts[-1]+(amount-1)*steps[-1]) < 2**31

    bases = list(accumulate(groups, initial=0))
    # Five short owners around distinct run lengths and three heavy ones.
    # Their target ranks include an interior leaf boundary, a final tuple,
    # and a central tuple. Rotate the assignment to A cardinalities.
    pool = set(range(K)) - set(heavy)
    selected = []
    for size in (1, 9, 31, 34, 65):
        i = min(pool, key=lambda a: (abs(groups[a]-size), a))
        pool.remove(i)
        selected.append((i, rng.randrange(groups[i])))
    left, middle, right = heavy[0], heavy[3], heavy[-1]
    selected.extend(((left, L-bases[left] % L), (middle, groups[middle]//2),
                     (right, groups[right]-1)))
    selected = selected[shift:] + selected[:shift]
    return dict(starts=starts, steps=steps,
                tenants=[i+1 for i, r in selected],
                ranks=[r for i, r in selected],
                slots=[bases[i]+r for i, r in selected],
                offsets=[starts[i]+r*steps[i]-key
                         for key, (i, r) in enumerate(selected, 1)])


def jobs():
    for b, L in ((8, 261), (32, 1051)):
        for j, (name, small, large, bands) in enumerate(DESIGN):
            K, n, width = small if b == 8 else large
            layout = ('cluster', 'mix')[(j + (b == 32)) % 2]
            tag = f'mixed-b{b}-{name}-{layout}'
            rng = random.Random(tag)
            groups, heavy = _population(rng, K, n, bands)
            extra = _keys(rng, groups, heavy, L, 2*j + (b == 32))
            q = dict(tag=tag, k=19, initial=76, n=n, actual=K, width=width,
                     block=b, L=L, groups=groups, profile=name, layout=layout,
                     arms=p.p.ARM.copy(), sizes=list(u.SIZES), hook=p.d.c.LIB,
                     hook_build=p.d.c.BUILD, **extra)
            order = NAMES.copy()
            random.Random(tag+'order').shuffle(order)
            yield tag, dict(p.v.params(q, 'stride_mixed'), order=order, reps=3,
                            meter=p.d.PLUGIN[str(b)])


def fixture(q):
    """Keep actual counts in all data checks but 19 in the stale sample."""
    K = q['actual']
    assert q['k'] == 19 and q['initial'] == 76 and len(q['groups']) == K
    assert sum(q['groups']) == q['n'] <= 45000
    current = dict(q, k=K, initial=4*K)
    sql = u.fixture(current)
    # first_unseen validates ids, exact A counts, ranks and all group
    # lengths against K. Only the initial ANALYZE used a smaller K here.
    old = p.d.s.init(current)
    assert sql.startswith(old)
    sql = p.d.s.init(q) + sql[len(old):]
    prior = f'cardinality(most_common_freqs)={K}'
    assert sql.count(prior) == 1
    sql = sql.replace(prior, 'cardinality(most_common_freqs)=19')
    if q['layout'] == 'cluster':
        # ORDER BY output columns a,id. No change to key membership.
        original = 'FROM numbered ORDER BY hashint4(code+147),code;'
        assert sql.count(original) == 1
        sql = sql.replace(original, 'FROM numbered ORDER BY 3,1;')
    else:
        assert q['layout'] == 'mix'
    return sql
