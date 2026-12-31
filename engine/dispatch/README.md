# Would the version statistics stop a bad switch?

For one value of `ver`, 499 of 2,000 rows matched. Opening the second
index after checking the unique one took 38.56 µs. With the frequency
check it took 25.66 µs. The next test added matches after `ANALYZE`.

| Key 7, µs per call | Always U | Always V | Check U | Check U and statistics |
| --- | ---: | ---: | ---: | ---: |
| Popular | 25.22 | 36.16 | 38.56 | 25.66 |
| Stale | 25.53 | 34.35 | 38.56 | 38.13 |
| After a new ANALYZE | 26.06 | 33.62 | 37.25 | 25.69 |
| Rare | 25.35 | 7.12 | 11.35 | 11.58 |
| Midhot | 19.86 | 17.87 | 21.57 | 20.41 |

The check saved 33.5% on the popular value and 31.0% after a refresh.
It missed the stale case. With one match, taking V directly still saved
4.46 µs over checking first. The [later test](../confidence/README.md)
also includes the client.

[All times](time.csv) · [First reads](buffers.csv) · [SQL, plans and Workbench receipts](runs.tar.gz)

## The first batch

In 102 runs on separate clusters, the switch took 3 and 11 accesses on
the [two histories](../budget/README.md). Compact took 3 and 20.
Project took 8 and 9. Two of the 11 went to the decision. Staying with U
reuses the batch.

In matched and fanout, updating key 7 left 968 TIDs and a span of 58
blocks in both cases. U cost 18 in each. V cost 9 and 65. After paying
to choose V the totals were 11 and 67. The fanout results informed
the design of matched.

## What the timer includes

A writer held its transaction open. The `fixedu` and `fixedv` builds
ran plain index scans on `acct_u (code)` and `acct_ver (tenant, ver)`.
The `plain` rule switched to V if the first batch from U had more than
one TID. At plan time `mcv` saved the values of `ver` with a frequency
of at least 1% in the column statistics. At execution a matching second
parameter vetoed V. The threshold was fixed before measurement.

The shuffled build order reversed on alternate rounds. Each
case and build had four clusters in statstime and three in statscheck.
After two EXPLAINs and 32 warm-up calls per key, timing covered six
blocks of 500 calls. The timer covered SPI, parsing EXECUTE, plan lookup, opening
indexes, deciding, reading and checking the row. Building the generic
plan, reading the frequency list at plan time and running ANALYZE were
outside it. LABGEN was disabled. For each key, the reported median across
clusters uses the mean of three blocks per cluster. Small differences are
hard to interpret with this few repeats.

The neighbor test updated 6 and queried 7. Rare had one match. Midhot and
rarehold used 723 updates instead of 967, with 166 extra matches in
midhot. All runs included key 8 as a control.

## Check the records

Run these in this directory with Python 3.10 or later.

```sh
mkdir evidence
tar xzf runs.tar.gz -C evidence
python3 -B compare.py evidence
python3 -B summarize.py evidence statstime statscheck
python3 -B -m unittest discover
```

For new measurements use the disposable [budget setup](../budget/README.md)
with project and compact. Copy exec.c, plan.c, paths.c and variants.sh
to `~/lab`. Run `bash ~/lab/variants.sh BUILD` once each for mcv, plain,
fixedu and fixedv. Use a separate copy and the initial directory for
countprobe. Prepare the inputs with `stats_cases.py ~/lab/statstime`
and `follow.py ~/lab/statscheck`. Run the budget driver from the guest
home directory.

```sh
python3 lab/driver.py statstime 451 4 15633 mcv plain fixedu fixedv
python3 lab/driver.py statscheck 781 3 15633 mcv plain fixedu fixedv
```

The patch is specific to the lab table `acct` and session `btprobe`.
