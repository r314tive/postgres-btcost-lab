# One visible row

[The query](README.md) came from [t002854](snapshot/summaries/t002854.json).
I used a unique index on `code` with `INCLUDE (pad)` and a second index on
`(tenant, ver)`. Each update changed `ver`. I released the prepared
transaction and ran `ANALYZE` before the lookups.

The [saved runs](snapshot/records/t002854.json.gz) include the setup,
the probe and the plans. Both builds used a bitmap heap scan. The v2
patch picked `acct_u`. The unmodified server and the experimental
[project](snapshot/project.patch) patch picked `acct_ver`. Each probe
had already run once. Key 7 ran before key 8.

| Index | Key 8 | Key 7 |
| --- | ---: | ---: |
| acct_u | 4 | 304 |
| acct_ver | 5 | 5 |

I count shared and local buffer hits and reads at the root of
`EXPLAIN ANALYZE`, once. I'll call that sum B. A page may count more
than once. All four entries here were shared hits. The 172 heap blocks
for key 7 are a separate count of exact blocks in the bitmap.

## How often do I look up code 7?

For this table the two costs are `4 + 300p` and `5` if the share of
requests for key 7 is p. They meet at one request in 300.

I repeated the calculation for the 176 paired loads in the
`versions` family, including the ones without updates. Each load gets
the same weight. In the scripts `hot` means key 7 and `cold` means key 8,
regardless of the cache.

With the same p on every table the mean difference in B is

$$
B_{project} - B_{v2} = (161 - 8720p) / 176.
$$

These two builds tie at 1.8463%. At that point a third build costs less.

| Share of key 7 | Lowest mean B among the eight builds |
| --- | --- |
| Below 0.9113% | v2 |
| 0.9113% to 3.0672% | tail |
| Above 3.0672% | project, btmiss, center, hedge and locality |

Adjacent choices tie at the exact breakpoints. At 2%, project saves
0.076 accesses per call over v2 on average. If I keep the same overall
share and let it vary by table, the difference can be anywhere from
−5.085 to +0.915.

To find the lower bound I sort the tables by how much the difference
changes when a request moves from 8 to 7. I fill the smallest coefficient
first. Moving any available share from a larger coefficient to a smaller
one cannot increase the sum. Reversing the order gives the upper bound.
[mix.py](mix.py) uses fractions. [mix.html](mix.html) shows both bounds.

I did this calculation after seeing the results. It holds the measurements
fixed. Earlier reads can change later ones. This tells me nothing about
the frequency of these histories on a live server or how much planning
time they cost.

## Where the example came from

The [original controls](snapshot/baseline.zip) use a wide key and a
competing index. These are the counts from this reproduction, on a
different machine from the mailing list review.

| Query | PostgreSQL | v1 | v2 |
| --- | ---: | ---: | ---: |
| Equality on the whole key | 9,098 | 14 | 14 |
| Singleton ANY | 9,098 | 14 | 9,098 |
| Prefix and an id filter | 10 | 16,678 | 10 |
| Old entries before VACUUM | 5 | 4,070 | 5 |

On the 176 pairs, project beat v2 on key 7 and lost on key 8 in 89
loads. Both keys tied in 83. In four loads project lost on both keys.
All four followed a release and `ANALYZE` alone. So did t002854.
I [varied the two operations separately](NEXT.md). The
[20 cases](engine/matrix.md) reproduced the 240 original plans by
shape and B for the four builds tested.

## Held-out queries

The [snapshot](snapshot/README.md) has 2,991 loads and 182,828 plans
on PostgreSQL 20devel at [9a96fa1](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe),
Linux x86-64, 8 and 32 KiB blocks. The [frozen protocol](snapshot/frozen.json)
selected btmiss before the last 365 loads. These yielded 919 eligible
queries. The ratio compares B with the best measured alternative for
that query.

| Build | Sum of B | p95 ratio | Better / tied / worse than base |
| --- | ---: | ---: | ---: |
| base | 522,917 | 337.385 | — |
| v2 | 425,998 | 278.385 | 65 / 820 / 34 |
| tail | 240,499 | 124.167 | 109 / 768 / 42 |
| locality | 6,286 | 1.667 | 247 / 606 / 66 |
| project | 6,293 | 1.667 | 247 / 603 / 69 |
| btmiss | 6,293 | 1.667 | 247 / 603 / 69 |

Project and btmiss tied on every query. A few expensive scans account
for much of the sum. Choosing locality for its seven fewer accesses
would need a fresh test. Project and btmiss passed 243 of 243 regression
tests at 8 KiB. At 32 KiB they had the [same 30 differences](snapshot/notes/build-review.md)
as the base build. These patches are experiments.

[Browse the plans](plans.html) offline or see the
[original results](snapshot/results.md). I kept the original notebooks
in Russian and all 11,577 files listed in the manifest byte for byte for
[verification](snapshot/SHA256SUMS).

## Reproduction

Run these offline with Python 3.10 or later and its standard library.

```sh
python3 -B mix.py --verify
python3 -B mix.py --case t002854
python3 -B mix.py --hot 1/50 --horizon dirty
python3 -B visual.py --verify
python3 -B matrix.py
python3 -B snapshot/audit.py snapshot
python3 -B snapshot/notes/holdout_review.py --verify
python3 -B snapshot/notes/conclusion.py --verify
python3 -B snapshot/replay.py snapshot/records/t002854.json.gz
```

The last command checks the inputs without running SQL. To run a query
again see the [Linux replay](snapshot/replay.md) and the separate
[Workbench experiments](engine/README.md). Use a new disposable cluster
per case. The SQL prepares transactions, creates fixtures and changes
which indexes are available. Apply patches separately to clean source.

## Attribution

- [Ishay Wayner’s original proposal](https://www.postgresql.org/message-id/CANU4r6vPTPahHuojPh-50m1RoBLo-rkZ2WPLt2ULc-4SN7XbKA%40mail.gmail.com), [Ilmar Yunusov’s review](https://www.postgresql.org/message-id/CALCfnuq%2BafHgsZ8-8U-NkbLCAXNAcPHoMSG-Rs%3D2Ri6Spxjj4A%40mail.gmail.com) and [the v2 response](https://www.postgresql.org/message-id/CANU4r6t6%3D_ZDabF7VGEKRSQ7r2Grw6MUQA%3Dt4qoGA-%2B2WjC8rw%40mail.gmail.com). The lab extracts the selfuncs.c changes from the two proposals and compares them with experimental alternatives.
- The initial study also adapts [AutoReviewer cases](https://autoreviewer.hackorum.dev/p/postgres/t/t260628/v/3). The README inside baseline.zip gives the individual case references.
- [PostgreSQL copyright and permission notice](COPYRIGHT.postgresql) applies to the PostgreSQL material included here. The original source revision is pinned above.
