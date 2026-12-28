"""Blind pairs for the physical cost of looking up an absent trailing id.

Each pair starts with the same small, balanced population and ANALYZE.
The same rows are then appended in the same order. Only rows with ids
outside every probe change tenant. In 'pile' they go under prefix 1 and
leave short runs for the other tenants. In 'fan' they extend every run.
This changes leaf occupancy and the distances between skip targets.

All queried id values stay in tenant 1, including repeated ids. Their
multiplicities, heap positions and opportunities for deduplication agree
within each pair. C has no matching id, E and X have one each. In every
case the A side has enough matches to fill even an 8-per-prefix budget.
The actual B-tree work must be measured, including any page splits.

The caller supplies the hook and renders the episodes. The fixture
returns ordinary SQL with the original shape and stale-statistics checks.
"""
if __package__:
    from . import tail_stale as s
else:
    import tail_stale as s


# Block KiB, tenants, width, pre-ANALYZE rows, large, small, both, order.
# A few distinct old keys per tenant keep all prefixes present in both
# members without already filling a separate leaf for each tenant.
DESIGN = (
    (8,   19, 320,  7*19, 15371,  281,  493, 'cluster'),
    (32,  83, 168,  5*83, 19607, 1499, 1157, 'stripe'),
    (32, 293,  96, 4*293, 13183, 2789, 2339, 'mix'),
    (8,  881, 224, 3*881, 12373, 7267,  679, 'mix'),
)


def jobs(seq=s.SEQ, arms=s.ARMS):
    """Eight (tag, q) pairs. Pass the caller's sequence and arms as needed."""
    for b, k, w, n, large, small, both, pattern in DESIGN:
        for layout in ('pile', 'fan'):
            tag = f'quota-b{b}-k{k}-w{w}-{layout}'
            q = s.params(tag, b, k, w, n, large, small, both, pattern,
                         'quota_fresh', seq, 5, arms)
            assert 1 <= k <= 900 and n % k == 0 and n < q['n'] <= 60000
            assert w <= 340 and large > small > 17 + 8*(k-1)
            yield tag, q


def fixture(q):
    groups = s.groups(q)
    k = q['k']
    layout = q['tag'].rsplit('-', 1)[-1]
    assert layout in ('pile', 'fan')
    assert groups['C'][1:] == (0, 0) and groups['X'][1:] == groups['E'][1:] == (1, 1)
    sql = s.fixture(q)
    # In s.append, ii=j exactly for a row matching a probed id. The rest
    # have ii above 2,000,000. Keep the stream, ORDER BY and ids intact.
    prefix = '3100000019::bigint+43*ii,'
    spread = f'1+(i+j-1)%{k}'
    original = prefix + spread + ','
    assert sql.count(original) == 1
    tenant = '1' if layout == 'pile' else f'CASE WHEN ii=j THEN 1 ELSE {spread} END'
    sql = sql.replace(original, prefix + tenant + ',')

    # Confirm the relocation independently of the nine marginal/joint
    # checks. Original rows have 1001 <= id code < 2,000,000.
    hits = sum(b for _, b, _ in groups.values())
    filler = sum(a-z for a, _, z in groups.values())
    assert hits + filler == q['n'] - q['initial']
    assert groups['X'][0] - groups['X'][2] >= k
    last = 3100000019 + 43*len(groups)
    lower = 3100000019 + 43*2000000
    expected = 1 if layout == 'pile' else k
    return sql + rf"""SELECT 1 / ((count(DISTINCT tenant_id)={k}
    AND count(*) FILTER (WHERE id<={last} AND tenant_id=1)={hits}
    AND count(*) FILTER (WHERE id>={lower})={filler}
    AND count(DISTINCT tenant_id) FILTER (WHERE id>={lower})={expected})::int)
    AS layout_ok FROM t \gset
"""
