"""Independent replay for ordered page streams. See bitmap-math.md for scope."""
from functools import cache

@cache
def bucket_hash(x):
    x = ((x ^ (x >> 16)) * 0x85ebca6b) & 0xffffffff
    x = ((x ^ (x >> 13)) * 0xc2b2ae35) & 0xffffffff
    return x ^ (x >> 16)

def loss(pages, block, kb, variant='base'):
    assert variant in ('base','tbunit','tbgeom')
    limit = kb * 1024 // {8: 64, 32: 176}[block]
    if len(set(pages)) <= limit:
        return set()
    span = block * 32
    slots = [None] * 256
    n = start = 0
    batch = 1
    headers, lossy = set(), set()

    def grow():
        nonlocal slots
        old = slots
        slots = [None] * (2 * len(old))
        cut = next(i for i, key in enumerate(old)
                   if key is None or bucket_hash(key) % len(slots) == i)
        for key in old[cut:] + old[:cut]:
            if key is None:
                continue
            i = bucket_hash(key) % len(slots)
            while slots[i] is not None:
                i = (i + 1) % len(slots)
            slots[i] = key

    def insert(key):
        nonlocal n
        if n >= int(0.9 * len(slots)):
            grow()
        size = len(slots)
        i = bucket_hash(key) % size
        distance = 0
        while slots[i] is not None:
            if slots[i] == key:
                return False
            if distance > (i - bucket_hash(slots[i])) % size:
                j = (i + 1) % size
                moves = 0
                while slots[j] is not None:
                    j = (j + 1) % size
                    moves += 1
                if moves > 150 and n >= 0.1 * size:
                    grow()
                    return insert(key)
                while j != i:
                    slots[j] = slots[j - 1]
                    j = (j - 1) % size
                break
            distance += 1
            i = (i + 1) % size
            if distance > 25 and n >= 0.1 * size:
                grow()
                return insert(key)
        slots[i] = key
        n += 1
        return True

    for p in pages:
        if p in lossy:
            continue
        insert(p)
        if p in headers:
            lossy.add(p)
        if n <= limit:
            continue
        size = len(slots)
        target = limit//2 if variant=='base' else limit-(batch-1)
        for step in range(size):
            j = (start - step) % size
            q = slots[j]
            if q is None or q % span == 0:
                continue
            next_start = (j - 1) % size
            while True:
                k = (j + 1) % size
                if slots[k] is None or bucket_hash(slots[k]) % size == k:
                    break
                slots[j] = slots[k]
                j = k
            slots[j] = None
            n -= 1
            header = q - q % span
            if not insert(header) and header not in headers:
                lossy.add(header)
            assert size == len(slots)
            headers.add(header)
            lossy.add(q)
            if n <= target:
                start = next_start
                if variant=='tbgeom': batch=min(limit//2,2*batch)
                break
        if n > target:
            limit = 2 * n
    return lossy
