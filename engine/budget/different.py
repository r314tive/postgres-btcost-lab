"""Vary feedback provenance and the fraction of all updates in the prior batch."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "signal"))
import fixtures


PIN = b"PREPARE TRANSACTION 'bt_hold';\n"
ANALYZE = b"ANALYZE acct;\n"
LOOKUP = b"SELECT * FROM acct WHERE code = 'account-code-with-long-name-%040d';\n"
SPLITS = ((1199, 1199), (1199, 256), (1024, 175), (768, 431))


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(old)
    return source.replace(old, new)


def cells() -> dict[str, bytes]:
    base = fixtures.dev()["t002844-pinned-before.sql"]
    ddl, chain = base.split(PIN)
    ddl, tail = ddl.split(b"BEGIN;\n")
    chain, rest = chain.split(ANALYZE)
    if not chain.startswith(b"DO $$") or chain.count(b"COMMIT;") != 1:
        raise ValueError("unexpected updates")

    # Keep both relations and both update histories in *both* treatments.
    # Only the paid probe changes relation. Its plan is recorded separately
    # because trial.decode checks OBS prior against acct_u by name.
    mirror = ddl.replace(b"acct_", b"other_").replace(b"acct", b"otheracct")
    check = (b"SELECT 1 / (('acct_u'::regclass <> 'other_u'::regclass)::int)"
             b" AS distinct_indexes \\gset\n")
    both = (ddl + mirror + check + b"BEGIN;\n" + tail + PIN + chain +
            chain.replace(b"UPDATE acct ", b"UPDATE otheracct ") +
            ANALYZE + b"ANALYZE otheracct;\n" + rest)
    other = once(both, LOOKUP % 7, (LOOKUP % 7).replace(b"FROM acct ", b"FROM otheracct "))
    out = {"oid-pinned-same.sql": both,
           "oid-pinned-other.sql": once(other, b"\\echo OBS prior", b"\\echo STEP other")}

    # Every old version comes from an indexed update. For the last two
    # cases the total is still 1199 and a check of only the low eight
    # count bits would alias the batch for key 9 with the full table.
    for seven, nine in SPLITS:
        first = once(chain, b"1..1199 LOOP", b"1..%d LOOP" % seven)
        second = once(chain, b"previous_ver int := 7;", b"previous_ver int := 9;")
        second = once(second, b"1..1199 LOOP", b"1..%d LOOP" % nine)
        second = second.replace(b"2000 + i", b"%d + i" % (2000 + seven))
        post = once(rest, LOOKUP % 7, LOOKUP % 9)
        if post.count(b"', 3199)") != 3:
            raise ValueError("expected three hot queries")
        post = post.replace(b"', 3199)", b"', %d)" % (2000 + seven))
        out[f"split{seven}x{nine}-pinned-nine.sql"] = (
            ddl + b"BEGIN;\n" + tail + PIN + first + second + ANALYZE + post)
    return out
