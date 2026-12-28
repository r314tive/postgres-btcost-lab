"""Emit an offline 2 x 2 follow-up from the five paired trials. Never connects to a DB."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re

from mix import ROOT, blocks, require

CASES = {
    # Values from the original experiment. Each tuple is (cold, hot).
    # These are controls for the input records, not predictions for a rerun.
    "t002643": ((3, 8), (9, 9)),
    "t002808": ((3, 3), (5, 5)),
    "t002827": ((4, 4), (5, 5)),
    "t002844": ((3, 3), (5, 5)),
    "t002854": ((4, 304), (5, 5)),
}
RELEASE = "ROLLBACK PREPARED 'bt_hold';\n"
ANALYZE = "ANALYZE acct;\n"
VACUUM = "VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF, ANALYZE) acct;\n"


def build():
    manifest = dict(row.split("  ", 1)[::-1] for row in
                    (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
    sqls = {}
    for key, expected in CASES.items():
        name = f"records/{key}.json.gz"
        blob = (ROOT / name).read_bytes()
        require(hashlib.sha256(blob).hexdigest() == manifest[name], key)
        raw = json.loads(gzip.decompress(blob))
        require(raw["block"] == 8 and raw["params"]["horizon"] == "dirty", key)
        for build_name, want in zip(("v2", "project"), expected):
            got = tuple(blocks(raw["plans"][build_name][q]) for q in ("cold", "hot"))
            require(got == want, (key, build_name, got))
        setup = raw["setup"]
        require(setup.endswith(RELEASE + ANALYZE) and setup.count(RELEASE) == 1, key)
        common = setup[:-len(RELEASE + ANALYZE)]
        probe = raw["probe"]
        require(common.count("PREPARE TRANSACTION 'bt_hold'") == 1 and
                RELEASE not in probe and probe.endswith("\n"), key)
        require(re.findall(r"^\\echo CASE (\w+)$", probe, re.M) ==
                ["hot", "cold", "hot_force_u", "cold_force_u", "hot_force_ver", "cold_force_ver"], key)
        for pinned in (False, True):
            for vacuum in (False, True):
                tag = ("pinned" if pinned else "released") + ("-vacuum" if vacuum else "-analyze")
                pre, post = ("", RELEASE) if pinned else (RELEASE, "")
                sql = common + pre + (VACUUM if vacuum else ANALYZE) + probe + post
                require(sql.count(RELEASE) == 1 and
                        (sql.index(RELEASE) > sql.index(probe)) == pinned, tag)
                if not pinned and not vacuum:
                    require(sql == setup + probe, key)
                sqls[f"{key}-{tag}.sql"] = sql.encode("utf-8")
    require(len(sqls) == len(set(sqls.values())) == 20, "non-unique cells")
    return sqls


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, help="new directory, never overwritten")
    args = ap.parse_args()
    files = build()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        lines = []
        for name, body in sorted(files.items()):
            (args.out / name).write_bytes(body)
            lines.append(f"{hashlib.sha256(body).hexdigest()}  {name}\n")
        (args.out / "SHA256SUMS").write_bytes("".join(lines).encode("ascii"))
    print("OK: 5 original controls, 20 distinct SQL files, no server started")


if __name__ == "__main__":
    main()
