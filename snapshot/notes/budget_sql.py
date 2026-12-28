"""One statement for PQprepare with text and bigint parameters.
Use the column's own ordering, including when its collation is the database
default. Keep prefix_adapt's retry path identical for an isolated comparison.
"""


def query(n: int) -> str:
    """Return all matching ids, switching at n visible candidates for a."""
    if type(n) is not int or not 2 <= n <= 256:
        raise ValueError("n must be an integer in [2, 256]")
    return f"""WITH first_rows AS MATERIALIZED
  (SELECT id FROM t
   WHERE a >= $1 AND a <= $1
   ORDER BY a
   LIMIT {n}),
retry AS MATERIALIZED
  (SELECT count(*) = {n} AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1
  AND (SELECT needed FROM retry)"""
