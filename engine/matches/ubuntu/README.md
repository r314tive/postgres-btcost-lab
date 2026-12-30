# Taking the three tests to Ubuntu

I used the [same application](../../hosts/ready/one.md) and
[eight files](../linux.md#take-the-scripts-along) on Ubuntu 24.04.5,
with 4 GiB and guest CPUs `0,2,4,6,8,10` out of twelve. I used
a fresh boot for each test. All ran on the same Windows host.

The [pilot](pilot) stopped after the controls.
The reader rejected it as a complete run. The three experiments
below have six schedules each and **353,894,400 measured calls**
in all. I kept the controls separate.

| Experiment | Timed clusters | Measured calls | Controls | Test | Recheck |
| --- | ---: | ---: | ---: | ---: | ---: |
| [16, 64 or 112 matches](entries/receipt.json) | 288 | 70,778,880 | 102 | 2,004 | 3 |
| [Two column lists](cutoffs/receipt.json) | 768 | 188,743,680 | 99 | 6,077 | 7 |
| [Two insert orders](layouts/receipt.json) | 384 | 94,371,840 | 100 | 2,695 | 5 |

The times are in seconds. I ran the application controls first.
Each test includes its own control. I also copied each completed
schedule out of the guest. The last column covers rereading the
last schedule and rebuilding the tables.

## How many matches?

I used four readers, with one handling all 240 calls on code 7.
The other three made 720 calls on code 8. Times are µs to the last
reply divided by 960. The choice and any fallback count.

The [same prediction](../plan.md) missed after both update
histories. I expected to give up 3 ± 0.75 µs in saving on the
same connection when going from 16 to 112 matches. The saving
fell on all six schedules. The mean drop was 1.354 µs after 473
updates and 1.555 after 715. Here are the savings against
unmodified PostgreSQL.

| Updates | 16 matches | 64 | 112 |
| ---: | ---: | ---: | ---: |
| 473 | +0.544 | −0.907 | −1.217 |
| 715 | +1.099 | +0.694 | −0.363 |

At 112 matches after 715 updates, [replaying the choice](entries/tables/prices.csv)
saved 0.530 µs. Choosing cost 0.751 over replay. That left a
loss of 0.221 on the diagnostic build. I don't charge it twice.

## Two column lists

I added `ver` to ANALYZE. My [patch](../limit/README.md) then
skipped the second index at 125 or 122 matches.

I included one measured ANALYZE per 100,000 calls on each side.
Saved is the time without `ver` minus the time with it.

| Updates | Matches | Without | With | Saved | 95% interval | Positive |
| ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 473 | 125 | 28.816 | 27.449 | +1.367 | +0.787 to +1.788 | 6/6 |
| 715 | 122 | 27.987 | 30.229 | −2.242 | −3.347 to −1.202 | 0/6 |

At 125 the faster version still took 0.521 µs more than unmodified
PostgreSQL on warm calls before the ANALYZE charge. At 122, without
`ver`, replaying the choice saved 1.488 µs. Making it cost 1.219
over replay. I kept 0.269 µs on that diagnostic build.

[Change the ANALYZE charge](refresh.html) offline. Using these
means, at 125 the extra column pays for itself at about 835 calls
per ANALYZE. At 122 the live calls alone already cost more.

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

## Two insert orders

I changed the [insert order](../layout/README.md) before building
the indexes. The same matches occupied 29 pages on Spread and two
on Close. My rule chose the second index on code 7 and kept the
first on code 8 in both layouts.

I measured the saving against the original statement on the same
connection. Close improved the saving in all 24 comparisons. Only
one of the four means reached the 1 µs I had expected.

| Updates | Matches | Spread | Close | Change | 95% interval | Positive |
| ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 473 | 64 | −0.603 | +0.162 | +0.765 | +0.561 to +0.950 | 6/6 |
| 473 | 112 | −1.113 | −0.237 | +0.876 | +0.719 to +1.003 | 6/6 |
| 715 | 64 | +0.409 | +1.235 | +0.826 | +0.644 to +0.996 | 6/6 |
| 715 | 112 | −0.091 | +0.923 | +1.014 | +0.851 to +1.167 | 6/6 |

With 715 updates and 112 matches I lost 0.093 µs against unmodified
PostgreSQL on Spread and saved 0.776 on Close. On Close my
[diagnostic build](layouts/tables/prices.csv) saved 1.580 by
replaying the answer. Choosing cost 0.874, leaving 0.706.

After 473 updates with the same 112 matches I still lost 0.320
against unmodified PostgreSQL on Close. I haven't included the
cost of changing an existing table.

## Check the records

I rebuilt all fourteen tables on Windows. The CSV files matched
the three guest outputs. The [reader](../check_ubuntu.py) also checks the ten
programs, both controls for each run, the observations and replies.
From `engine/matches` in a clean checkout with Python 3.10 or later,
run

```sh
python3 -B check_ubuntu.py
python3 -B same.py --ubuntu
```

[Run on Linux](../linux.md) · [Check each saved schedule](../../hosts/rounds/README.md)
