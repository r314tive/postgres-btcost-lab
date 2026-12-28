"""Change the horizon during the observed probe, independently of the horizon at planning."""
from pathlib import Path
import sys
import design
from trial import require
from seen_design import transform

CASES = ("t002808", "t002844", "t002854")
ARMS = ("pinned-before", "pinned-after")
BUILDS = ("project", "seen")


def cells():
    original = design.matrix.build()
    result = {}
    release = b"ROLLBACK PREPARED 'bt_hold';\n"
    start = b"BEGIN;\nSELECT current_setting('enable_seqscan')"
    stop = b"PREPARE bt_probe("
    for case in CASES:
        sql = transform(original[case+"-pinned-analyze.sql"], True)
        require(sql.endswith(release) and sql.count(release) == 1 and sql.count(start)==1, case)
        head, body = sql[:-len(release)].split(start)
        prior, rest = body.split(stop,1)
        for arm in ARMS:
            before = arm == ARMS[0]
            check = b"SELECT 1 / ((count(*) = %d)::int) AS pin_ok FROM pg_prepared_xacts \\gset\n"
            # Catalog is sampled while pinned in both. End the prior transaction
            # in both, so a change of transaction is not the intentional contrast.
            result[case+"-"+arm+".sql"] = (
                head + (release if before else b"") + check % int(not before) +
                start + prior + b"COMMIT;\n" + (b"" if before else release) +
                check % 0 + b"BEGIN;\n" + stop + rest)
    return result


if __name__ == "__main__":
    design.save(cells(), Path(sys.argv[1]) / "horizon")
