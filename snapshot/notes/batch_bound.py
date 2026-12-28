"""Two fixed physical states, a single decision, and seven possible scans.

Run from work/next with python -B notes/batch_bound.py. No server needed.
"""
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import gzip
import json

RAW = Path(__file__).resolve().parents[1] / 'evidence'
ARMS = ('a', 'i', 'ba', 'bi', 'ai', 'ia', 'seq')


def solve(left, right):
    """Primal by two-action mixtures. Dual by two-state prior."""
    opt = min(left), min(right)
    q = [(F(x, opt[0]), F(y, opt[1])) for x, y in zip(left, right)]
    pure = min((max(q[j]), ARMS[j]) for j in range(len(ARMS)))
    choices = [(pure[0], pure[1], pure[1], F(1))]
    priors = {F(0), F(1)}
    for j, k in combinations(range(len(ARMS)), 2):
        a, b = q[j]
        c, d = q[k]
        slope = (a - b) - (c - d)
        if not slope:
            continue
        alpha = (d - c) / slope
        if 0 <= alpha <= 1:
            val = alpha * a + (1 - alpha) * c
            assert val == alpha * b + (1 - alpha) * d
            choices.append((val, ARMS[j], ARMS[k], alpha))
        p = (d - b) / slope
        if 0 <= p <= 1:
            priors.add(p)
    primal = min(choices)
    dual = max((min(p * a + (1 - p) * b for a, b in q), p) for p in priors)
    assert primal[0] == dual[0] <= pure[0]
    print('B', left, right, 'opt', opt)
    print('pure', pure[1], pure[0], float(pure[0]))
    print('mixed', *primal[1:], primal[0], float(primal[0]), 'prior', dual[1])
    return pure[0], primal[0]


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def buffers(node):
    return sum(node[f'{kind} {op} Blocks']
               for kind in ('Shared', 'Local') for op in ('Hit', 'Read'))


def middle():
    tag = 'b32-w700-k110-n4000-middle'
    docs = {s: read(RAW / f'{s}-{tag}.json.gz')
            for s in ('bitmap_control', 'bitmap_eval', 'bitmap_stale', 'batch')}
    plans = {}
    for series, raw in docs.items():
        for part in raw['parts']:
            v = part['v']
            logs = {}
            for j, ((m, arm, key, rep, _), doc) in enumerate(zip(raw['labels'], part['plans'])):
                if m != 16384 or key not in ('X', 'C') or rep != 1:
                    continue
                plans[series, v, arm, key] = buffers(doc['Plan'])
                if series == 'batch' and arm == 'native':
                    logs[key] = part['diag'][j]
            if series == 'batch':
                assert logs['X'] == logs['C'] and len(logs['X']) == 2
    table = []
    for key in ('X', 'C'):
        row = tuple(plans['bitmap_control', 'base', arm, key] for arm in ARMS)
        for series, version in (('bitmap_eval', 'bmguard'), ('bitmap_stale', 'bmstale')):
            assert plans[series, version, 'native', key] == row[4] == row[5]
        table.append(row)
    assert solve(*table) == (F(25, 22), F(1393, 1228))

def geometry(n, suffix=0):
    """SQL row ordinals determine the TIDs in both fixed-width heaps."""
    cap = next(j - 1 for j in range(1, 512) if 8144 - 28*j < 819)
    assert cap == 261
    m = 512 + suffix
    assert m % cap and (m+n) % cap
    starts = (0, 512)
    for side in range(2):
        prefix = range(starts[side], starts[side]+512)
        end = 1024 + n + side * suffix
        tail = range(end, end + suffix)
        batches = []
        for state in range(2):
            length = m + (n if side == state else 0)
            first = prefix[:cap]
            assert len(first) == cap < length
            last = tail[-(length % cap):][::-1] if suffix else ()
            if suffix:
                assert len(last) == length % cap < length
            batches.append((first, last))
        assert batches[0] == batches[1]
    u = (n + m + cap - 1) // cap
    v = (n + m + 156) // 157
    assert v >= u + 2
    assert u + v >= 2 * (u + 2)
    print('n', n, 'm', m, 'leaves', u, 'heap minimum', v,
          'lower bound numerator', 2 * (u + 2))
    return u


def main():
    middle()
    for n in (100000, 200000, 400000, 800000):
        geometry(n)
    for n in (100224, 783000):
        geometry(n, 512)


if __name__ == '__main__':
    main()
