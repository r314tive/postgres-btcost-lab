"""Descriptive latency summaries for independent pairs of fresh clusters."""

from math import isfinite
from statistics import median


def _median_interval(deltas):
    """Narrowest equal-tailed, non-randomized 95% sign-test interval.

    For iid pair differences and a continuous distribution at the median,
    [D_(k), D_(n-k+1)] covers with probability 1 - 2*P(Bin(n, .5) < k).
    Atoms at the median can increase coverage. Keep all ties, including zeros.
    """
    n = len(deltas)
    space = 1 << n
    tail = 0
    coefficient = 1
    k = 0
    # Compare each tail with 1/40 using integers, without rounding a quantile.
    while k < n // 2 and 40 * (tail + coefficient) <= space:
        tail += coefficient
        coefficient = coefficient * (n - k) // (k + 1)
        k += 1
    if not k:
        return None, None
    ordered = sorted(deltas)
    return [ordered[k - 1], ordered[-k]], (space - 2 * tail) / space


def summarize(values: list[tuple[float, float]]) -> dict:
    """One (before, after) pair of mean microseconds per call per cluster pair.

    Each pair has equal weight regardless of SQL iteration counts. Negative
    after-minus-before values mean lower latency. The percentage is the median
    of pairwise percent changes, not a ratio of two marginal medians.
    delta_ci95_us and ci95_coverage are None for fewer than six pairs.
    The latter is a coverage probability (0..1), conservative with ties.
    """
    if not values:
        raise ValueError("at least one cluster pair is required")
    before, after, deltas, changes = [], [], [], []
    for a, b in values:
        if not (isfinite(a) and isfinite(b) and a > 0 and b >= 0):
            raise ValueError("expected finite times, before > 0 and after >= 0")
        delta = b - a
        pct = (delta / a) * 100.0
        if not isfinite(pct):
            raise ValueError("nonfinite percent change")
        before.append(a)
        after.append(b)
        deltas.append(delta)
        changes.append(pct)
    interval, coverage = _median_interval(deltas)
    return dict(pairs=len(deltas),
                before_us=median(before), after_us=median(after),
                delta_us=median(deltas), change_pct=median(changes),
                faster=sum(d < 0 for d in deltas), equal=deltas.count(0),
                slower=sum(d > 0 for d in deltas),
                delta_ci95_us=interval, ci95_coverage=coverage)
