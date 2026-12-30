# A failed control

I stopped at the first control, before running the six
[schedules](plan.md). Code 8 was in a different place in the two
copies. The check in the [original script](https://github.com/r314tive/postgres-btcost-lab/blob/61a3e40/engine/matches/heap_order.py)
caught it on the default idle setting.

| Matches | Order | Code 7 | Code 8 | Pages with matches |
| ---: | --- | --- | --- | ---: |
| 32 | Spread | (0,7) | (0,39) | 1 |
| 32 | Close | (0,7) | (0,8) | 1 |
| 84 | Spread | (0,7) | (1,21) | 2 |
| 84 | Close | (0,7) | (0,8) | 2 |

The four builds [agreed](rejected.json) on each row.
I had put the matching rows together on both tables.

## Which i?

This smaller example shows the problem.

```sql
SELECT g.i AS input, CASE WHEN i = 3 THEN 0 ELSE i END
FROM generate_series(1, 3) AS g(i)
ORDER BY i;
```

The second column gets the [name of the ELSE expression](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/parser/parse_target.c#L1749-L1757).
An unqualified `ORDER BY i` [prefers the output column](https://www.postgresql.org/docs/18/queries-order.html).
The input order is 3, 1, 2. With `ORDER BY g.i` it's 1, 2, 3.

I used `ORDER BY g.i` for Spread and kept the permutation for
Close. After the timed calls I now check the order of the visible
codes by tuple location. I compare the SHA-256 of that list with
the expected order of 11,999 codes. Code 9 has a new version.
I check its values along with the other 11,999.

I kept the page and timing predictions. The failed control supplies
no times to the comparison. The earlier [count](../probe.py) and
[column list](../analyze_column.py) runs have no added sort.

If you have the optional ZIP starting with `7eb21596`, rebuild it
using [these instructions](../linux.md#take-the-scripts-along) before
running `heap_order.py`. Only that script changed inside the ZIP.
