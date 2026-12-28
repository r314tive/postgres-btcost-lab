"""Add one physical U scan to one matrix.build() cell before plan creation.

The runner flushes prior pending stats before SET random_page_cost and
selects unaligned, tuples-only, quiet psql output. No extra connection.
"""
import re

LABELS = (b"hot", b"cold", b"hot_force_u", b"cold_force_u",
          b"hot_force_ver", b"cold_force_ver")
WARM = b"\\g /dev/null\n"
ANCHOR = b"BEGIN;\nPREPARE bt_probe("
MARKER = b"\\echo OBS prior\n"
PROBE = re.compile(
    rb"^EXPLAIN \(ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON\) EXECUTE "
    rb"bt_probe\(('account-code-with-long-name-[0-9]{40}'), [0-9]+\)\n"
    rb"\\g /dev/null\n\\echo CASE (\w+)\n\\g\n", re.M)
PRIOR = br"""SELECT current_setting('enable_seqscan') AS seq,
       current_setting('enable_bitmapscan') AS bitmap,
       current_setting('enable_indexscan') AS idx,
       current_setting('enable_indexonlyscan') AS ios
\gset seen_saved_
SET LOCAL enable_seqscan = off;
SET LOCAL enable_bitmapscan = off;
SET LOCAL enable_indexscan = on;
SET LOCAL enable_indexonlyscan = off;
\echo OBS prior
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)
SELECT * FROM acct WHERE code = %s;
SET LOCAL enable_indexonlyscan = :'seen_saved_ios';
SET LOCAL enable_indexscan = :'seen_saved_idx';
SET LOCAL enable_bitmapscan = :'seen_saved_bitmap';
SET LOCAL enable_seqscan = :'seen_saved_seq';
"""


def transform(body: bytes, hot: bool) -> bytes:
    """Preserve setup, six labels and controls. Delete all silent warmups."""
    if type(body) is not bytes or type(hot) is not bool:
        raise TypeError("expected SQL bytes and a boolean")
    pairs = PROBE.findall(body)
    if (body.count(ANCHOR) != 1 or body.count(WARM) != len(LABELS) or
            b"\\echo OBS " in body or body.count(b"\\echo CASE ") != len(LABELS) or
            tuple(label for _, label in pairs) != LABELS):
        raise ValueError("unexpected matrix SQL layout")
    keys = [key for key, _ in pairs]
    expected = [b"'account-code-with-long-name-%040d'" % n for n in (7, 8)]
    if keys != expected * 3:
        raise ValueError("unexpected probe keys")
    prior = PRIOR % keys[0 if hot else 1]
    out = body.replace(WARM, b"")
    return out.replace(ANCHOR, b"BEGIN;\n" + prior + b"PREPARE bt_probe(", 1)
