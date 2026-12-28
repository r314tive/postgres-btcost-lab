"""Paired histories for executor decisions. Freeze both arms before measurement."""
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "budget"))
import workloads


SEED = 920039
BANDS = (
    (1, 20), (90, 149), (150, 199), (200, 249), (250, 299), (300, 349),
    (350, 399), (400, 480), (481, 650), (651, 1200), (1201, 1799), (2140, 2200),
)
PREVIOUS = {141, 327, 513, 652, 759, 947, 953, 1061, 1133, 1199, 1284}
TRAP_COUNT = 967


def counts():
    """Draw once per band. Six bands focus on 150..480 indexed updates."""
    rng = random.Random(SEED)
    draws = tuple(rng.randint(lo, hi) for lo, hi in BANDS)
    if len(set(draws)) != 12 or set(draws) & (PREVIOUS | {TRAP_COUNT, 1}):
        raise ValueError("unusable or repeated history length")
    return draws


def cells() -> dict[str, bytes]:
    # The original generator disables tracking only for the writer. It commits
    # after ANALYZE, before the first probe, restoring the initial value of ver.
    spec = [(f"h{i:02d}", n) for i, n in enumerate(counts())]
    return workloads.twins(spec)


def traps() -> dict[str, bytes]:
    """Challenge the V fallback while preserving the original 2000 unique codes.

    The 498 additional copies of (tenant=1,ver=7) span the heap. Index U still
    has a single live row for code 7. A writer must change exactly its own code
    even when its starting version matches many other codes.
    """
    programs = workloads.twins([("fanout", TRAP_COUNT)])
    result = {}
    for key in (6, 7):
        name = f"fanout-pinned-key{key}.sql"
        sql = workloads.once(
            programs[name],
            b"lpad(i::text, 40, '0'), i, 'x'\n",
            b"lpad(i::text, 40, '0'), CASE WHEN i >= 12 AND mod(i,4)=0 THEN 7 ELSE i END, 'x'\n",
        )
        where = b" WHERE ver=CASE WHEN i=1 THEN %d ELSE 4999+i END" % key
        code = b" AND code = 'account-code-with-long-name-%040d'" % key
        result[name] = workloads.once(sql, where + b";", where + code + b";")
    return result
