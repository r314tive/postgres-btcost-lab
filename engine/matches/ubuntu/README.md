# Taking the three tests to Ubuntu

I used the [same application](../../hosts/ready/one.md) and
[eight files](../linux.md#take-the-scripts-along) on Ubuntu 24.04.5,
with six of twelve virtual CPUs. I ran each experiment on a fresh
boot. This is still a guest on the same host.

The [pilot](pilot) has only the control for the two column lists.
The reader rejected it as a complete run. The rows below each have
six schedules. The counts exclude the controls.

| Test | Timed clusters | Measured calls |
| --- | ---: | ---: |
| [16, 64 or 112 matches](entries/tables/predictions.csv) | 288 | 70,778,880 |
| [Two column lists](cutoffs/tables/predictions.csv) | 768 | 188,743,680 |

## How many matches?

On the same connection, going from 16 to 112 matches cut the
saving by 1.354 µs after 473 updates and by 1.555 after 715.
Both falls were smaller than the [prediction](../plan.md).
I kept all six schedules in each comparison.

## Two column lists

I added `ver` to ANALYZE. My [patch](../limit/README.md) then
skipped the second index at 125 or 122 matches. I timed both
column lists with four readers. One reader did all 240 lookups
on code 7. The other three did the 720 on code 8.

I divided the time to the last reply by 960. Both columns include
the choice, any fallback and one ANALYZE per 100,000 calls. Saved
is the time without `ver` minus the time with it, in µs per call.

| Updates | Matches | Without | With | Saved | 95% interval | Positive |
| ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 473 | 125 | 28.816 | 27.449 | +1.367 | +0.787 to +1.788 | 6/6 |
| 715 | 122 | 27.987 | 30.229 | −2.242 | −3.347 to −1.202 | 0/6 |

At 125 the faster version still took 0.521 µs more than unmodified
PostgreSQL on warm calls before the ANALYZE charge. At 122, without
`ver`, replaying the choice saved 1.488 µs. Making it cost 1.219
over replay. I kept 0.269 µs on that diagnostic build.

## Same number of matches

I made [one prediction](../limit/same.md) before the Ubuntu run.
Here I measured the saving against the original plan on the same
connection, including the ANALYZE charge. At 128 matches the gain
from adding `ver` was +1.468 µs after 473 updates and −0.540 after
715. I calculated the difference before rounding. It was +2.007
at 128 and +0.065 at 129.

Subtracting the second difference from the first left **+1.942 µs**.
I expected at least 1 µs on average. I got more than 1 on each
[schedule](same.csv). Using only live times gave +2.681. With
only code 8 the original comparison gave −0.030.

| 1 | 2 | 3 | 4 | 5 | 6 | Mean | 95% interval |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| +2.095 | +2.698 | +1.661 | +2.315 | +1.141 | +1.744 | +1.942 | +1.538 to +2.338 |

I resampled six whole schedules within this boot, using all 46,656
ordered draws. The two histories also differ in key sequence and
release order. This doesn't give a price per update.

## Check the records

I checked the receipts and rebuilt the tables on Windows. The
CSV files matched the ones I made in the guest. The decision
and any discarded work count in the live times.

From `engine/matches` in a clean checkout, run

```sh
python3 -I -B analyze_column.py ubuntu/pilot/samples/jcheck --read
python3 -B check_matches.py --local ubuntu/entries/samples --out entries-local
python3 -B check_limit.py --local ubuntu/cutoffs/samples --out cutoffs-local
python3 -B same.py --ubuntu
```

The two insert orders are still to come.
