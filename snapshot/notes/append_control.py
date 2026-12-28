"""Pure INSERT control for the held versions experiments, PostgreSQL/psql.

Feed render(p) to psql -X -qAt -v ON_ERROR_STOP=1 in a fresh database.
Use autocommit, max_prepared_transactions >= 1 and one bt_hold per cluster.
If setup is interrupted, ROLLBACK PREPARED 'bt_hold' in that database.
"""
from pathlib import Path
import sys

if not (Path(__file__).resolve().parent / "versions_sweep.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import versions_sweep

_original = versions_sweep.render


def render(p: dict) -> str:
    """Keep initial keys, indexes and probes. Replace every UPDATE with a new row.

    append_rows defaults to the reference updates count. sample='before' keeps
    the initial ANALYZE, 'after' adds another ANALYZE under the same pin.
    No original account changes: hot and cold use (code 7, ver 7) and (8, 8).
    """
    sample = p.get("sample", "before")
    if p.get("family", "versions") != "versions" or p.get("horizon", "held") != "held":
        raise ValueError("append controls require family=versions and horizon=held")
    if sample not in ("before", "after"):
        raise ValueError("sample must be before or after")
    rows = p.get("append_rows", p.get("updates", 8000))
    # Zero updates in the parent renderer preserves both original probe values
    # and makes the replacement independent of the text of the UPDATE loop.
    sql = _original(dict(p, updates=0))
    start = max(1000, p.get("n", 35) + p.get("bloat", 0), p.get("padding", 0))
    if type(rows) is not int or not 0 <= rows <= 2147483647 - start:
        raise ValueError("append_rows must be a nonnegative integer fitting the version range")

    anchor = "CREATE INDEX acct_ver ON acct (tenant, ver);"
    pin = "PREPARE TRANSACTION 'bt_hold';"
    final = "VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF, ANALYZE) acct;"
    if sql.count(anchor) != 1 or sql.count(pin + "\n" + final) != 1:
        raise ValueError("versions_sweep setup changed")
    sql = sql.replace(anchor, anchor + "\nANALYZE acct;")
    # One new code and one new version per transaction. Keep the original
    # row width, tenant and per-row commits, and avoid prior filler keys.
    append = f"""DO $$
BEGIN
    FOR i IN 1..{rows} LOOP
        INSERT INTO acct (tenant, code, ver, pad)
        VALUES (1, '{versions_sweep._PREFIX}' || lpad(({start} + i)::text, 40, '0'),
                {start} + i, 'x');
        COMMIT;
    END LOOP;
END
$$;"""
    followup = "ANALYZE acct;" if sample == "after" else ""
    return sql.replace(final, append + "\n" + followup)


if __name__ == "__main__":
    if sys.argv[1:] == ["--guest"]:
        versions_sweep.render = render
        import guest
    else:
        import json
        sys.stdout.write(render(json.load(sys.stdin)))
