"""Paired changes in the density of short prefixes below a long head.

The original K tenants have four rows each at ANALYZE. Afterward the
first H receive most new rows. Another F rows go to new tenants. Within
a pair each head tenant has exactly the same rows, as do the K-H old
tenants. The same F rows occupy the new tail in both members. Only their
tenant numbers change. The new numbers span the same interval in both.

Both indexes are rebuilt from scratch. Every (tenant_id, id) is unique
and fixed width. Assuming equal leaf packing, every two consecutive
separator ranks in the new tail have different tenants when their gap
exceeds the largest short group. Thus both roots should show the same
number of runs, even though leaf prefixes differ greatly in density.
This predicts a run count, not byte-identical pivot keys. Measure the
actual shape using quota_result.AUX. In particular, keep the largest N
on 32 KiB so an extra internal level is unlikely.
"""
if __package__:
    from . import quota_result as v
else:
    import quota_result as v


K = 43
SIZES = (12, 35, 83, 147, 293, 648, 1751, 3677)
# N -> (block sizes, width, H, F, rows per new tenant in sparse / dense).
# The first two populations are repeated at both page sizes.
DESIGN = {
    31760: ((8, 32), 212, 1,  8064, 112, 3),
    46820: ((8, 32), 100, 2, 14976, 144, 2),
    65620: ((32,),   268, 3, 23232, 176, 4),
}


def jobs():
    """Five populations times two densities, with quota_result's fields."""
    for n, (blocks, w, _, _, _, _) in DESIGN.items():
        for b in blocks:
            for layout in ('sparse', 'dense'):
                tag = f'density-b{b}-k{K}-n{n}-w{w}-{layout}'
                q = dict(tag=tag, k=K, initial=4*K, n=n, width=w, block=b,
                         layout=layout, arms=v.p.ARM.copy(), sizes=list(SIZES),
                         hook=v.c.LIB, hook_build=v.c.BUILD)
                yield tag, v.params(q, 'density')


def fixture(q):
    """Reuse the original SQL, changing only the post-ANALYZE placement."""
    n = q['n']
    blocks, width, head, fresh, sparse, dense = DESIGN[n]
    assert q['block'] in blocks and q['width'] == width
    assert q['initial'] == 4*K and q['k'] == K and q['stage'] == 'density'
    assert 0 < head < K and 0 < dense < sparse < 200
    assert fresh % sparse == fresh % dense == 0
    size = {'sparse': sparse, 'dense': dense}[q['layout']]
    new = fresh // size
    # One forced tenant-1 row per requested akey plus the background akey.
    pinned = len(q['sizes']) + 1
    movable = n - q['initial'] - pinned
    assert sum(q['sizes']) < n - q['initial'] and min(q['sizes']) >= 1
    assert movable > fresh and movable % 2 == 1
    assert (fresh-1)*(new-1) < 2**31

    # Rank the non-pinned rows, then permute them with a power of two
    # modulo an odd population. This is a bijection. It spreads the short
    # tenants over akeys independently of the final heap insertion order.
    ranked = f"""FROM (SELECT mark.*,
          (((row_number() OVER (PARTITION BY (rn=1) ORDER BY i) - 1)
              * 4096) % {movable})::int AS slot FROM mark) AS ranked ORDER BY"""
    # The integer map j -> floor(j*(F-1)/(new-1)) on [0,new) is strictly
    # increasing with endpoints 0 and F-1. Every j occurs 'size' times.
    placement = f"""(CASE WHEN slot < {fresh}
          THEN {K+1} + (slot % {new}) * {fresh-1} / {new-1}
          ELSE 1 + (slot - {fresh}) % {head} END)"""

    # Check the full frequency spectrum and all pinned ids independently.
    per, extra = divmod(movable - fresh, head)
    test = rf"""SELECT 1 / ((count(*)={K+new} AND min(tenant_id)=1
    AND max(tenant_id)={K+fresh}
    AND sum(freq) FILTER (WHERE tenant_id>{K})={fresh}
    AND sum(fixed) FILTER (WHERE tenant_id=1)={pinned}
    AND bool_and(freq=CASE
        WHEN tenant_id<={head} THEN {4+per} + (tenant_id<={extra})::int
            + CASE WHEN tenant_id=1 THEN {pinned} ELSE 0 END
        WHEN tenant_id<={K} THEN 4 ELSE {size} END))::int) AS density_ok
    FROM (SELECT tenant_id,count(*) AS freq,
          count(*) FILTER (WHERE id<=3100000019::bigint+43*900) AS fixed
          FROM t GROUP BY tenant_id) d \gset
"""
    sql = v.fixture(dict(q, layout='grow'))
    for old, replacement in (
        ('FROM mark ORDER BY', ranked),
        (f'1+(i-1)%{n//4}', placement),
        (f'count(DISTINCT tenant_id)={n//4}', f'count(DISTINCT tenant_id)={K+new}'),
    ):
        assert sql.count(old) == 1, old
        sql = sql.replace(old, replacement)
    # Keep both hook checks, function registration and ACLs unchanged.
    before_hook = v.c.load_hook()
    assert sql.count(before_hook) == 1
    return sql.replace(before_hook, test + before_hook)
