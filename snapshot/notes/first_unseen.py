"""Unseen unequal but contiguous integer prefixes for a root/first-leaf test.

stream() yields jointleaf_plan parameters. fixture(q) returns the load and
the usual bitmap and root hooks. The caller adds any meter and chooses
builds, repetitions and arms. jointleaf_plan.keys works unchanged.

Group sizes, id progressions, tenants, ranks and slots are ground truth
for auditing the experiment. Keep these out of the estimator. Tenant
numbers start at one. Both the local rank and global B-tree slot start
at zero. Slot L is the first position on the second regular leaf.
"""
from bisect import bisect_right
from itertools import accumulate
import random

if __package__:
    from . import jointleaf_plan as p
else:
    import jointleaf_plan as p


# Profile, K at 8 and 32 KiB, text width. All profiles have unequal groups.
DESIGN = (
    ('tall',    72, 26, 144),
    ('stairs',  95, 42, 104),
    ('small',   68, 29, 212),
    ('opening', 81, 31, 162),
    ('braid',   83, 32, 118),
    ('short',  139, 61, 192),
    ('blocks',  88, 35, 248),
    ('pairs',   92, 40, 130),
)
SIZES = (20, 39, 73, 137, 281, 519, 1031, 2000)


def _groups(name, L, K, rng):
    lo, hi = (3*L+4)//5, 14*L//5
    pick = rng.randint
    if name == 'tall':
        return [hi, L] + [pick(L, hi) for _ in range(K-2)]
    if name == 'stairs':
        return [L+1+(j*j+13*j) % 31 for j in range(K)]
    if name == 'small':
        return [lo] + [pick(L+1, hi) for _ in range(K-1)]
    if name == 'opening':
        return [pick(lo, L-1) if j < 6 else pick(L, hi) for j in range(K)]
    if name == 'braid':
        return [pick(lo, L-1) if j % 2 else pick(2*L, hi) for j in range(K)]
    if name == 'short':
        return [pick(lo, L-1) for _ in range(K)]
    if name == 'blocks':
        return [pick(lo, L-1) if (j//7) % 2 else pick(2*L, hi) for j in range(K)]
    # Short and long groups add up to two leaves. This tests repeated
    # exact realignments even though the groups themselves are unequal.
    assert name == 'pairs' and K % 2 == 0
    a = [pick(lo, L-1) for _ in range(K//2)]
    return [g for x in a for g in (x, 2*L-x)]


def _codes(name, L, groups, rng):
    """Starts and steps in units of 43. Different residues rule out ties."""
    starts, steps = [], []
    K = len(groups)
    for tenant, g in enumerate(groups, 1):
        if name in ('stairs', 'opening', 'pairs'):
            start, slope = 0, 1
        elif name == 'blocks':
            start, slope = ((tenant-1)//7 % 3)*L, 1
        elif name == 'short':
            start, slope = L-g, 1
        else:
            start, slope = rng.randrange(L), rng.randint(1, 3)
        starts.append(20000 + tenant + K*start)
        steps.append(K*slope)
    return starts, steps


def stream():
    for b, L in ((8, 261), (32, 1051)):
        for index, (name, k8, k32, w) in enumerate(DESIGN):
            K = k8 if b == 8 else k32
            tag = f'unseen-b{b}-k{K}-{name}'
            rng = random.Random(tag)
            groups = _groups(name, L, K, rng)
            starts, steps = _codes(name, L, groups, rng)
            ends = list(accumulate(groups))
            n = ends[-1]
            assert len(groups) == K and len(set(groups)) > 1
            assert 3*L <= 5*min(groups) and 5*max(groups) <= 14*L
            assert sum(SIZES) < n < (50000 if b == 8 else 85000)
            # A first-page pair, an interior leaf edge, a tenant edge,
            # two unaligned positions and the two ends of the index.
            j = 5*K//6
            slots = [0, L-1, L, rng.randrange(3*L, n//3),
                     (n//(2*L))*L + index % 3 - 1, ends[2*K//3-1]-1,
                     ends[j-1]+rng.randrange(groups[j]), n-1]
            # Rotate selectivities relative to the eight physical positions.
            shift = (index + (3 if b == 32 else 0)) % 8
            slots = slots[shift:] + slots[:shift]
            owners = [bisect_right(ends, z) for z in slots]
            ranks = [z-(ends[i]-groups[i]) for z, i in zip(slots, owners)]
            offsets = [starts[i] + r*steps[i] - key
                       for key, (i, r) in enumerate(zip(owners, ranks), 1)]
            q = dict(tag=tag, k=K, initial=4*K, n=n, width=w, block=b,
                     layout=name, arms=p.p.ARM.copy(), sizes=list(SIZES),
                     hook=p.d.c.LIB, hook_build=p.d.c.BUILD, offsets=offsets,
                     L=L, groups=groups, starts=starts, steps=steps,
                     slots=slots, tenants=[i+1 for i in owners], ranks=ranks)
            assert len(set(slots)) == 8 and len(set(owners)) >= 5
            yield tag, p.v.params(q, 'first_unseen')


def targets(q):
    """List of (key number, A matches, id, tenant, local rank, global slot)."""
    out = []
    rows = zip(q['sizes'], q['offsets'], q['tenants'], q['ranks'], q['slots'], strict=True)
    for j, (size, off, tenant, rank, slot) in enumerate(rows, 1):
        i = tenant - 1
        code = q['starts'][i] + rank*q['steps'][i]
        assert 0 <= i < q['k'] and 0 <= rank < q['groups'][i]
        assert slot == sum(q['groups'][:i]) + rank
        assert off+j == code and code > 8
        out.append((j, size, p.ID+43*code, tenant, rank, slot))
    # All new literals and all eight placeholders have ten digits. The
    # replacement loop in p.keys cannot rematch one of these new values.
    assert len({row[2] for row in out}) == len(out) == 8
    assert all(10**9 < row[2] < 10**10 for row in out)
    return out


def _values(rows):
    return ',\n    '.join('('+','.join(map(str, row))+')' for row in rows)


def fixture(q):
    """Build fresh rows over stale tenant stats, refresh only a and id."""
    tg = targets(q)
    spec = _values((i, g, start, step) for i, (g, start, step) in enumerate(
        zip(q['groups'], q['starts'], q['steps'], strict=True), 1))
    pins = _values((tenant, rank, key) for key, _, _, tenant, rank, _ in tg)
    # Reserve one row per key. Distribute the other A matches independently
    # of heap order, tenant number, and the rank of the eight selected ids.
    cutoffs = accumulate(size-1 for size in q['sizes'])
    choices = ' '.join(f'WHEN pos<={end} THEN {j}' for j, end in enumerate(cutoffs, 1))
    width = q['width']
    template = p.v.fixture(dict(q, layout='fan'))
    before, _, suffix = template.partition('WITH extra AS (')
    assert before == p.d.s.init(q)
    marker = 'REINDEX TABLE t;'
    assert suffix.count(marker) == 1
    tail = marker + suffix.split(marker, 1)[1]
    insert = f"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
WITH spec(tenant_id,amount,origin,stride) AS (VALUES {spec}),
pins(tenant_id,r,akey) AS (VALUES {pins}),
expanded AS (
    SELECT tenant_id,r,origin+r*stride AS code
    FROM spec CROSS JOIN LATERAL generate_series(0,amount-1) AS g(r)
), numbered AS (
    SELECT tenant_id,code,akey,
           row_number() OVER (PARTITION BY (akey IS NULL)
                              ORDER BY hashint4(code+211),code) AS pos
    FROM expanded LEFT JOIN pins USING (tenant_id,r)
)
INSERT INTO t SELECT {p.ID}::bigint+43*code,tenant_id,
    rpad('s'||lpad((CASE WHEN akey IS NOT NULL THEN akey {choices}
           ELSE 900 END)::text,7,'0'),{width},'x'),repeat('z',140)
    FROM numbered ORDER BY hashint4(code+147),code;
"""
    # The template retains shape_ok, prior_ok, both library checks and
    # the lab_root_runs registration. Verify all hit ranks independently.
    checks = rf"""SELECT 1 / ((min(tenant_id)=1 AND max(tenant_id)={q['k']}
    AND array_agg(amount ORDER BY tenant_id)=ARRAY[{','.join(map(str,q['groups']))}])::int)
    AS groups_ok FROM (SELECT tenant_id,count(*)::int AS amount FROM t GROUP BY tenant_id) g \gset
WITH wanted(j,amount,id,tid,local_rank,global_slot) AS (VALUES {_values(tg)}),
ordered AS (
    SELECT id,tenant_id,a,
        row_number() OVER (PARTITION BY tenant_id ORDER BY id)-1 AS r,
        row_number() OVER (ORDER BY tenant_id,id)-1 AS slot
    FROM t
), freq AS (SELECT a,count(*) AS hits FROM t GROUP BY a)
SELECT 1 / ((count(*)=8 AND bool_and(o.tenant_id=w.tid AND o.r=w.local_rank
    AND o.slot=w.global_slot AND f.hits=w.amount
    AND o.a=rpad('s'||lpad(w.j::text,7,'0'),{width},'x')))::int) AS targets_ok
    FROM wanted w JOIN ordered o ON o.id=w.id JOIN freq f ON f.a=o.a \gset
"""
    return before + insert + tail + checks
