"""Generate F010-style version histories for an isolated PostgreSQL database.

Feed render(params) to Linux psql -X -qAt -v ON_ERROR_STOP=1 (autocommit).
Use max_prepared_transactions >= 1. The GID bt_hold is cluster-wide: run one
case at a time per cluster. If interrupted, issue ROLLBACK PREPARED 'bt_hold'
in the affected database before discarding it. acct remains for inspection.
"""

_EXPLAIN = "EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)"
_PREFIX = "account-code-with-long-name-"


def _integer(p, key, default, lo, hi):
    value = p.get(key, default)
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{key} must be an integer between {lo} and {hi}")
    return value


def _accounts(first, last, tenant):
    return f"""INSERT INTO acct
SELECT {tenant}, '{_PREFIX}' || lpad(i::text, 40, '0'), i, 'x'
FROM generate_series({first}, {last}) AS g(i);"""


def _measurements(hot_ver, force):
    # Prepare afresh after every DDL change. Never rely on cached plan invalidation
    # across a subtransaction abort. Each pair shares one prepared statement.
    sql = ["BEGIN;"]
    if force:
        other = "ver" if force == "u" else "u"
        sql.extend([f"DROP INDEX acct_{other};", "SET LOCAL enable_seqscan = off;"])
    sql.append("PREPARE bt_probe(text, int) AS "
               "SELECT * FROM acct WHERE code = $1 AND ver = $2;")
    suffix = "_force_" + force if force else ""
    for label, key, ver in (("hot", 7, hot_ver), ("cold", 8, 8)):
        query = f"{_EXPLAIN} EXECUTE bt_probe('{_PREFIX}{key:040d}', {ver})"
        # \g without a new query repeats the previous query, including EXECUTE.
        sql.extend([query, r"\g /dev/null", rf"\echo CASE {label}{suffix}", r"\g"])
    sql.extend(["DEALLOCATE bt_probe;", "ROLLBACK;"])
    return sql


def render(p: dict) -> str:
    """Return one self-contained script with exactly six CASE/JSON results.

    Defaults: n=35, updates=8000, padding=bloat=0, include=True,
    horizon='held', mode='custom', rpc=4. Additional metadata is ignored.
    In every variant the same old transaction pins the versions during writes.
    held: VACUUM with the pin, release after measuring.
    clean: release first, then VACUUM with index cleanup.
    dirty: release first, ANALYZE only. Reads can prune or mark dead entries.
    """
    n = _integer(p, "n", 35, 35, 2000)
    updates = _integer(p, "updates", 8000, 0, 12000)
    padding = _integer(p, "padding", 0, 0, 200000)
    bloat = _integer(p, "bloat", 0, 0, 100000)
    include = p.get("include", True)
    horizon = p.get("horizon", "held")
    mode = p.get("mode", "custom")
    rpc = p.get("rpc", 4)
    if type(include) is not bool:
        raise ValueError("include must be a bool")
    if horizon not in ("held", "clean", "dirty"):
        raise ValueError("horizon must be held, clean or dirty")
    if mode not in ("custom", "generic"):
        raise ValueError("mode must be custom or generic")
    if type(rpc) not in (int, float) or rpc not in (1.1, 4):
        raise ValueError("rpc must be 1.1 or 4")

    sql = ["CREATE TABLE acct (tenant int, code text, ver int, pad text) "
           "WITH (autovacuum_enabled = false);"]
    # Leave the last live account just beyond the padding if we will truncate
    # a bloat tail. This keeps empty padding pages out of both index builds.
    anchor = bool(padding and bloat)
    sql.append(_accounts(1, n - int(anchor), 1))
    if padding:
        sql.append(f"INSERT INTO acct (tenant, ver) "
                   f"SELECT 0, i FROM generate_series(1, {padding}) AS g(i);")
    if anchor:
        sql.append(_accounts(n, n, 1))
    if bloat:
        sql.append(_accounts(n + 1, n + bloat, -1))
    if padding:
        sql.extend(["DELETE FROM acct WHERE tenant = 0;",
                    "VACUUM (TRUNCATE OFF, ANALYZE) acct;"])
    covering = " INCLUDE (pad)" if include else ""
    sql.append(f"CREATE UNIQUE INDEX acct_u ON acct (code){covering};")
    if bloat:
        sql.extend(["DELETE FROM acct WHERE tenant = -1;",
                    "VACUUM (INDEX_CLEANUP ON, TRUNCATE ON, ANALYZE) acct;"])
    sql.append("CREATE INDEX acct_ver ON acct (tenant, ver);")

    sql.extend(["BEGIN;", r"SELECT pg_current_xact_id() AS held_xid \gset",
                "PREPARE TRANSACTION 'bt_hold';"])
    # The version key is unique in the generated data even for n > 1000.
    # Locate the next update via acct_ver to avoid rescanning O(updates^2)
    # historical entries on the hot code while constructing the fixture.
    offset = max(1000, n)
    if updates:
        sql.append(f"""DO $$
DECLARE
    previous_ver int := 7;
BEGIN
    FOR i IN 1..{updates} LOOP
        UPDATE acct SET ver = {offset} + i
        WHERE tenant = 1 AND ver = previous_ver;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'missing hot account at iteration %', i;
        END IF;
        previous_ver := {offset} + i;
        COMMIT;
    END LOOP;
END
$$;""")
    release = "ROLLBACK PREPARED 'bt_hold';"
    if horizon != "held":
        sql.append(release)
    if horizon == "dirty":
        sql.append("ANALYZE acct;")
    else:
        sql.append("VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF, ANALYZE) acct;")
    sql.extend([f"SET random_page_cost = {rpc};",
                f"SET plan_cache_mode = force_{mode}_plan;"])
    for force in ("", "u", "ver"):
        sql.extend(_measurements(offset + updates if updates else 7, force))
    if horizon == "held":
        sql.append(release)
    return "\n".join(sql) + "\n"
