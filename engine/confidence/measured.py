"""Standalone latency validation, identical to dispatch/timing.py."""
import math

ORDER = (7, 8, 8, 7, 7, 8)
N = 500
WARM = 32

def means(bench):
    """Validate STEP bench, then return {7: mean_us_7, 8: mean_us_8}."""
    if [bench[k] for k in ("before","after","custom","warm","n")] != [
            2, 2+2*WARM+len(ORDER)*N, 0, WARM, N]:
        raise ValueError("execution counts")
    batches = bench["batches"]
    if tuple(b["key"] for b in batches) != ORDER:
        raise ValueError("batch order")
    for b in batches:
        if not math.isfinite(b["us"]) or b["us"] <= 0:
            raise ValueError("elapsed time")
        for field in ("u_scans","v_scans","u_tids","v_tids"):
            if type(b[field]) is not int or b[field] < 0:
                raise ValueError(field)
    return {k:sum(b["us"] for b in batches if b["key"] == k)/ORDER.count(k) for k in (7,8)}
