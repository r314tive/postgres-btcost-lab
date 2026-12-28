"""Emit one standalone wide-index experiment for psql on Linux.

Run in a disposable database with psql -X -qAt -v ON_ERROR_STOP=1 -f file.sql.
Autocommit is required. Each CASE line is followed by one EXPLAIN JSON array.
Names ending in _force_<index> are counterfactuals, not normal planner choices.
The original wide-key workload is Ishay Wayner's PostgreSQL attachment 211726.
"""

import math


def _integer(p, key, default, low, high):
    value = p.get(key, default)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} must be an integer in [{low}, {high}]")
    return value


def _choice(p, key, options):
    value = p.get(key, options[0])
    if type(value) is not str or value not in options:
        raise ValueError(f"{key} must be one of {options}")
    return value


def _flag(p, key, default):
    value = p.get(key, default)
    if type(value) is not bool:
        raise ValueError(f"{key} must be a bool")
    return value


def render(p: dict) -> str:
    """Render a UTF-8/ASCII script. Parameters not in this interface are ignored.

    n=100000, distinct=10, seed=0.42, width=1090, layout='random'|'sorted',
    stats='default'|'exact'|'stale', mode='custom'|'generic', rpc=4|1.1,
    extra=False, vacuum=True. Sorted means ordered by (a,b,c). Exact sets
    the distinct-count estimate of a only. Stale analyzes a quarter of the
    data and appends the remaining three quarters without refreshing stats.
    """
    n = _integer(p, "n", 100000, 12000, 100000)
    d = _integer(p, "distinct", 10, 1, n)
    width = _integer(p, "width", 1090, 960, 1130)
    seed = p.get("seed", 0.42)
    if type(seed) not in (int, float) or not 0 <= seed <= 1 or not math.isfinite(seed):
        raise ValueError("seed must be a number in [0, 1]")
    rpc = p.get("rpc", 4)
    if type(rpc) not in (int, float) or rpc not in (1.1, 4):
        raise ValueError("rpc must be 1.1 or 4")
    layout = _choice(p, "layout", ("random", "sorted"))
    stats = _choice(p, "stats", ("default", "exact", "stale"))
    mode = _choice(p, "mode", ("custom", "generic"))
    extra = _flag(p, "extra", False)
    vacuum = _flag(p, "vacuum", True)

    # Prefix length is fixed within a run, so a has precisely d distinct
    # values with width bytes apiece. At d=10 and width=1090 this matches
    # the original data. b and c retain the original ~675-byte widths.
    digits = len(str(d - 1))
    a = (f"left('A' || lpad((i % {d})::text, {digits}, '0') || "
         f"repeat(md5((i % {d})::text), 36), {width})")
    b = "'B' || (i % 97) || repeat(md5('b' || (i % 97)::text), 21)"
    c = "repeat(md5('c' || i::text), 21)"
    order = "random(), i" if layout == "random" else f"{a}, {b}, {c}, i"
    target = min(n, 12345)
    analyze = "VACUUM ANALYZE t;" if vacuum else "ANALYZE t;"
    lines = [
        r"\set ON_ERROR_STOP on",
        r"SELECT 'wide_sweep_' || pg_backend_pid() || '_' || pg_current_xact_id()::text AS lab \gset",
        'CREATE SCHEMA :"lab";',
        'SET search_path = :"lab", pg_catalog;',
        f"SET random_page_cost = {rpc};",
        f"SET plan_cache_mode = force_{mode}_plan;",
        "CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);",
        "ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;",
        "CREATE UNIQUE INDEX t_u ON t (a, b, c);",
        "CREATE INDEX t_x ON t (tenant_id, a);",
    ]
    indexes = ["t_u", "t_x"]
    if extra:
        lines.append("CREATE INDEX t_a ON t (a);")
        indexes.append("t_a")
    if stats == "exact":
        lines.append(f"ALTER TABLE t ALTER COLUMN a SET (n_distinct = {d});")

    # Compute the order once BEFORE the first ANALYZE can consume random
    # numbers. Only ids and ranks are staged, not the wide rows. Ordering
    # the input explicitly also keeps the two stale batches comparable.
    lines.extend([
        rf"SELECT setseed({seed}) \g /dev/null",
        "CREATE TEMP TABLE wide_ids AS",
        f"SELECT i, row_number() OVER (ORDER BY {order}) AS pos",
        f"FROM generate_series(1, {n}) AS g(i);",
    ])

    def load_batch(condition):
        lines.extend([
            "INSERT INTO t",
            f"SELECT i, 1, {a}, {b}, {c}",
            f"FROM pg_temp.wide_ids {condition}ORDER BY pos;",
        ])

    if stats == "stale":
        load_batch(f"WHERE pos <= {n // 4} ")
        lines.append(analyze)
        load_batch(f"WHERE pos > {n // 4} ")
    else:
        load_batch("")
        lines.append(analyze)
    lines.extend([
        "DROP TABLE pg_temp.wide_ids;",
        rf"SELECT a AS qa, b AS qb, c AS qc FROM t WHERE id = {target} \gset",
        rf"SELECT 1 / ((octet_length(:'qa') = {width})::int) AS width_checked \gset",
    ])

    def measure(name, types, predicate, args, keep=None):
        # All SQL identifiers here are fixed literals. Removing competing
        # indexes in a rollback-only transaction leaves all base plans alone.
        if keep is not None:
            others = ", ".join(idx for idx in indexes if idx != keep)
            lines.extend(["BEGIN;", f"DROP INDEX {others};", "SET LOCAL enable_seqscan = off;"])
        # PREPARE is session-scoped, so explicitly undo it before ROLLBACK.
        # \gset fails on both zero and multiple rows. Check the returned id as
        # well. That identical prepared execution is also the warm-up.
        execute = f"EXECUTE sweep_lookup({args})"
        lines.extend([
            f"PREPARE sweep_lookup({types}) AS SELECT id FROM t WHERE {predicate};",
            rf"{execute} \gset got_",
            rf"SELECT 1 / ((:'got_id'::bigint = {target})::int) AS id_checked \gset",
            rf"\echo CASE {name}",
            f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) {execute};",
            "DEALLOCATE sweep_lookup;",
        ])
        if keep is not None:
            lines.append("ROLLBACK;")

    def family(name, types, predicate, args):
        measure(name, types, predicate, args)
        for idx in indexes:
            measure(f"{name}_force_{idx}", types, predicate, args, idx)

    key_args = ":'qa', :'qb', :'qc'"
    family("full", "text, text, text", "a = $1 AND b = $2 AND c = $3", key_args)
    # This is a singleton array even in generic mode, rather than a parameter
    # of unknown array length. Its element value can still be unknown.
    family("any1", "text, text, text", "a = ANY(ARRAY[$1]) AND b = $2 AND c = $3", key_args)
    lines.append("CREATE INDEX t_by_id ON t (tenant_id, id);")
    indexes.append("t_by_id")
    family("prefix", "text, bigint", "a = $1 AND id = $2", f":'qa', {target}")
    lines.extend([
        'DROP TABLE :"lab".t;',
        "RESET search_path;",
        'DROP SCHEMA :"lab";',
        "RESET random_page_cost;",
        "RESET plan_cache_mode;",
    ])
    return "\n".join(lines) + "\n"
