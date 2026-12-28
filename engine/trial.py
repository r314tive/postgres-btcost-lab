"""One Workbench SQL workload on a disposable native cluster. Linux only."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess as sp
import tempfile
import time

HOME = Path.home()
LAB = HOME / "lab"
WB = HOME / "wb"
CLI = HOME / "pgworkbench"
VAR = HOME / "b8/variants"
WB_REV = "165b9eded991c9604c072c9f0d8580ec822b023e"
PG_REV = "9a96fa1fb5bb237355a81ae9580365c4193bb0fe"
SPEC = 'WORKLOAD_NAME="B-tree paired plans"\nWORKLOAD_KIND="sql"\nSQL="sql/bt.sql"\n'
CONF = """
max_prepared_transactions=2
shared_buffers='256MB'
autovacuum=off
checkpoint_timeout='30min'
max_wal_size='384MB'
jit=off
synchronous_commit=off
statement_timeout='100s'
"""
BEFORE = r"""\set ON_ERROR_STOP on
\set QUIET 1
\pset format unaligned
\pset tuples_only on
"""
CATALOG = r"""
SELECT pg_stat_force_next_flush();
\echo LAB catalog
SELECT json_build_object(
 'block', current_setting('block_size')::int,
 'version', current_setting('server_version'),
 'pin', (SELECT count(*) FROM pg_prepared_xacts),
 'physical', (SELECT json_agg(row_to_json(c)) FROM
  (SELECT relname,relpages,reltuples,relallvisible,pg_relation_size(oid) AS bytes
   FROM pg_class WHERE relnamespace='public'::regnamespace
    AND relkind IN ('r','i') ORDER BY 1) c),
 'counts', (SELECT row_to_json(s) FROM
  (SELECT n_live_tup,n_dead_tup,n_tup_upd,n_tup_hot_upd,n_tup_ins,n_tup_del
   FROM pg_stat_all_tables WHERE relid='acct'::regclass) s));
"""
AFTER = r"""
\echo LAB result
SELECT json_build_object('pins', (SELECT count(*) FROM pg_prepared_xacts),
 'keys', (SELECT json_agg(json_build_array(tenant,right(code,1),ver,pad) ORDER BY code)
 FROM acct WHERE code IN ('account-code-with-long-name-'||lpad('7',40,'0'),
                          'account-code-with-long-name-'||lpad('8',40,'0'))));
"""
LABELS = ("hot", "cold", "hot_force_u", "cold_force_u", "hot_force_ver", "cold_force_ver")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def wrap(sql):
    require(sql.count('SET random_page_cost') == 1, 'unexpected SQL')
    return BEFORE + sql.replace("SET random_page_cost", CATALOG + "SET random_page_cost") + AFTER


def indexes(p):
    return ([p["Index Name"]] if "Index Name" in p else []) + [
        i for child in p.get("Plans", []) for i in indexes(child)]


def decode(log, arm, hotver):
    chunks = {}
    for mark in re.finditer(r"^(?:CASE|LAB) (\w+)\r?\n\s*", log, re.M):
        key = mark[1]
        require(key not in chunks, "duplicate " + key)
        chunks[key], _ = json.JSONDecoder().raw_decode(log, mark.end())
    require(set(chunks) == set(LABELS) | {"catalog", "result"}, ("bad labels", list(chunks)))
    catalog, result = chunks.pop("catalog"), chunks.pop("result")
    require(catalog["block"] == 8192 and catalog["pin"] == int(arm.startswith("pinned-")), catalog)
    require(result == {"pins": 0, "keys": [[1, "7", hotver, "x"], [1, "8", 8, "x"]]}, result)
    plans = {}
    for k, body in chunks.items():
        require(len(body) == 1, k)
        p = body[0]["Plan"]
        require(p["Actual Loops"] == 1 and p["Actual Rows"] == 1, k)
        if "_force_" in k:
            require(indexes(p) == ["acct_" + k.split("_force_")[1]], k)
        plans[k] = body[0]
    prior = list(re.finditer(r"^OBS prior\r?\n\s*", log, re.M))
    if prior:
        require(len(prior) == 1, "duplicate prior observation")
        observed, _ = json.JSONDecoder().raw_decode(log, prior[0].end())
        require(len(observed) == 1, "prior quantity")
        po = observed[0]["Plan"]
        require(po["Node Type"] == "Index Scan" and indexes(po) == ["acct_u"]
                and po["Actual Rows"] == 1 and po["Actual Loops"] == 1, "prior path")
        catalog["prior"] = observed[0]
    return plans, catalog, result


def run(case, arm, build, rep, source, port=55633):
    require(os.geteuid() and 1024 <= port <= 65535, "run as an unprivileged user")
    require(re.fullmatch(r"[a-z][a-z0-9_]{0,20}", build), build)
    installation = VAR / build / "bin"
    sql = source.decode("utf-8")
    hotver = int(re.search(r"EXECUTE bt_probe\('[^']+', (\d+)\)", sql)[1])
    script = wrap(sql)
    spec_id = "sql/bt"
    sandbox = Path(tempfile.mkdtemp(prefix="bt-workbench-"))
    env = dict(HOME=str(HOME), PATH="/usr/local/bin:/usr/bin:/bin", LC_ALL="C",
               PGWORKBENCH_NATIVE_BINDIR=str(installation), PGWORKBENCH_RUNTIME="native",
               PGWORKBENCH_ROOT=str(sandbox), POSTGRES_HOST="127.0.0.1",
               POSTGRES_PORT=str(port), POSTGRES_DB="btwork", POSTGRES_USER="lab",
               POSTGRES_PASSWORD=secrets.token_hex(18), WORKLOAD_RUN_LOG="0", TOPOLOGY="single")
    data = sandbox / ".tmp/native/single/data"
    def cmd(*args, deadline=90):
        p = sp.run(args, cwd=sandbox, env=env, stdin=sp.DEVNULL, capture_output=True,
                   text=True, timeout=deadline)
        if p.returncode:
            msg = (p.stdout[-800:] + p.stderr[-1800:]).replace(env["POSTGRES_PASSWORD"], "***")
            raise RuntimeError(f"{args[0]} exit {p.returncode}\n{msg}")
        return p
    start = time.monotonic()
    try:
        # Never use the caller's .env, runtime state, installed profiles or DB.
        for item in ["scripts", "workloads", "profiles", "sql", "configs", "topologies"]:
            if (WB / item).is_dir():
                shutil.copytree(WB / item, sandbox / item)
        for item in [".env.example", "Makefile", "go.mod", "README.md"]:
            if (WB / item).is_file():
                shutil.copy2(WB / item, sandbox / item)
        (sandbox / "workloads/sql/bt.env").write_text(SPEC, encoding="utf-8")
        (sandbox / "sql/bt.sql").write_text(script, encoding="utf-8")
        plan = json.loads(cmd(CLI, "workload", "plan", "--json", spec_id).stdout)
        require(plan["kind"] == "sql" and plan["requires_postgres"], "wrong backend")
        cmd("scripts/runtime.sh", "up", "single")
        with (data / "postgresql.conf").open("a") as out:
            out.write(CONF)
        cmd("scripts/runtime.sh", "restart", "single")
        p = cmd(CLI, "workload", "run", "--json", spec_id, deadline=300)
        receipt = json.loads(p.stdout.replace(str(sandbox), "$WORKBENCH"))
        require(receipt["status"] == "passed" and receipt["workload_spec"] == spec_id
                and receipt["exit_code"] == 0 and receipt["workload_kind"] == "sql", receipt)
        try:
            plans, catalog, result = decode(p.stderr, arm, hotver)
            require(("prior" in catalog) == ("\\echo OBS prior" in sql), "missing prior")
        except Exception:
            print(p.stderr[:650].replace(env["POSTGRES_PASSWORD"], "***"), flush=True)
            raise
        return dict(case=case, arm=arm, build=build, rep=rep, plans=plans, catalog=catalog,
                    result=result, wb=receipt, postgres=PG_REV, workbench=WB_REV,
                    source_sha=sha(source), script_sha=sha(script.encode()), config_sha=sha(CONF.encode()),
                    binary_sha=sha((installation / "postgres").read_bytes()),
                    cli_sha=sha(CLI.read_bytes()), wall_s=round(time.monotonic()-start, 3))
    finally:
        if (data / "postmaster.pid").exists():
            cmd("scripts/runtime.sh", "down", "single")
        if not (data / "postmaster.pid").exists():
            shutil.rmtree(sandbox)


if __name__ == "__main__":
    sample = "t002643-released-analyze.sql"
    x = run("t002643", "released-analyze", "base", 0, (LAB / "cases" / sample).read_bytes())
    print(x["wb"], x["catalog"], x["result"])
