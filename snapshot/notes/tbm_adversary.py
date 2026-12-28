"""Deterministic 8 KiB page stream for tbm_lossify. No PostgreSQL required."""
from pathlib import Path
import sys


def _bucket(block: int, mask: int) -> int:
    # common/hashfn.h:murmurhash32, followed by SH_INITIAL_BUCKET.
    block = (block ^ (block >> 16)) * 0x85EBCA6B & 0xFFFFFFFF
    block = (block ^ (block >> 13)) * 0xC2B2AE35 & 0xFFFFFFFF
    return (block ^ (block >> 16)) & mask


def pages(cap: int = 1024) -> list[int]:
    """Return 2*cap zero-based block numbers in insertion order, one TID each."""
    if cap < 128 or cap & (cap - 1):
        raise ValueError("cap must be a power of two >= 128")
    mask = 2 * cap - 1
    even, odd = {}, {}
    for header in range(0, 0xFFFFFFFF, 256):
        slot = _bucket(header, mask)
        if slot & 1 or slot in even:
            continue
        even[slot] = header
        if len(even) == cap:
            break
    if len(even) != cap:
        raise ValueError("not enough distinct even buckets")
    # Round-robin offsets spread successful matches across existing chunks.
    for offset in range(1, 256):
        for header in even.values():
            block = header + offset
            if block == 0xFFFFFFFF:
                continue
            slot = _bucket(block, mask)
            if slot & 1:
                odd.setdefault(slot, block)
        if len(odd) == cap:
            return list(even.values()) + [odd[i] for i in range(1, mask + 1, 2)]
    raise ValueError("not enough distinct odd buckets")


def check(cap: int = 1024) -> None:
    """Compare exact sets of lossy blocks. Count iterator slots independently."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from bitmap_model import bucket_hash, loss
    finally:
        sys.path.pop(0)
    seq = pages(cap)
    size = 2 * cap
    headers = set(seq[:cap])
    extras = seq[cap:]
    slots = [bucket_hash(p) % size for p in seq]
    assert set(slots[:cap]) == set(range(0, size, 2))
    assert slots[cap:] == list(range(1, size, 2))
    assert all(p % 256 == 0 for p in headers)
    assert all(p % 256 and p - p % 256 in headers for p in extras)
    cursor = visits = 0
    for target in slots[cap:]:
        visits += (cursor - target) % size + 1
        cursor = (target - 1) % size
    assert visits == size + (cap - 1) * (size - 2)
    # Base falls back on the first overflow, tbgeom on the second.
    for variant, calls, probes in (("base", 1, size),
                                   ("tbunit", cap, visits),
                                   ("tbgeom", 2, size * 2)):
        expected = set(extras[:calls]) | {p - p % 256 for p in extras[:calls]}
        actual = loss(seq, 8, cap // 16, variant)
        assert actual == expected, (cap, variant, len(actual ^ expected))
        print(cap, variant, "calls", calls, "slots", probes,
              "lossy", len(actual), "exact", size - len(actual))


if __name__ == "__main__":
    for capacity in map(int, sys.argv[1:] or [1024]):
        check(capacity)
