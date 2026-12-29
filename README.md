# How much does a unique index lookup cost?

I ran this query for two account codes.

```sql
SELECT * FROM acct WHERE code = $1 AND ver = $2;
```

`code` is unique. I got one row each time.

With [v2](snapshot/v2.patch), PostgreSQL estimated the same cost for
both lookups, 8.41. Then I looked at the bitmap index scan.

| | Code 8 | Code 7 |
| --- | ---: | ---: |
| Rows from the index | 1 | 11,961 |
| Heap blocks visited | 1 | 172 |
| Shared buffer hits | 4 | 304 |

I had updated `ver` 11,960 times for code 7 while an old transaction
was open. I never changed the code.

There was another index on `(tenant, ver)`. Unmodified PostgreSQL used
it for both queries. Each took five buffer hits.

I'd save one hit on code 8 and spend another 299 on code 7. How often
would I have to look up code 7 for that to matter?

[The two plans](snapshot/records/t002854.json.gz) · [The calculation](README.en.md#how-often-do-i-look-up-code-7)

## Try it

Run these from the repository root with Python 3.10 or later.

```sh
python3 -B mix.py --case t002854
python3 -B mix.py --hot 0.02
```

The first command reads the saved plans. The second tries the same
question on 176 tables. You can change the mix in [mix.html](mix.html)
offline.

## Would I pay to check the other index?

I tried that in the executor on a smaller example with a plain index
scan. [The client test](engine/rules/README.md) includes the time spent
checking the other index, even when PostgreSQL keeps its original plan.

I ran the same 30 update histories twice. On warmed calls for code 7
in autocommit, two thresholds saved 3.39% in the [first run](engine/rules/results.md)
and 3.26% in the [repeat](engine/rules/repeat/results.md) against PostgreSQL.
A fitted table saved 2.40% and 1.71% before charging for training.
Both versions reuse memory for the B-tree batch.

[Four connections](engine/readers/README.md) · [Which reader finishes last?](engine/scaling/README.md)

[Experiments](engine/README.md) · [Notes](notes.md) · [Original review and patches](README.en.md#attribution) · [Reproduction](README.en.md#reproduction)
