"""Client with named prepared statements, simple query timer, bigint result checks."""
import hashlib
if __package__:
    from . import horizon_pq as h,reuse_pq as r
else:import horizon_pq as h,reuse_pq as r
CODE=h.CODE[:h.CODE.index('            if (PQnfields')]+r.CODE[r.CODE.index('            if (PQnfields'):r.CODE.index('            printf(')]+h.CODE[h.CODE.index('            printf(',h.CODE.index('            if (PQnfields')):]
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()
