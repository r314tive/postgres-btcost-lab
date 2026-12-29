# What if I leave the original plan in place?

I added this check after seeing the [first run](results.md).
In each cluster I had timed two prepared statements on the same
connections. A always used the original plan. B could switch.
On kpool both statements used the original plan.

I calculated how much more time the rule saved against kpool
when one reader got all the calls on key 7. A positive value
means a larger saving when the calls were concentrated.

Each cell gives µs per completed call and a paired 95% interval.

| Run | Rule | B | A | After subtracting A |
| --- | --- | ---: | ---: | ---: |
| First | kfixed | +0.920 (+0.247 to +1.599) | +0.200 (-0.190 to +0.738) | +0.487 (-0.026 to +0.975) |
| First | kplus | +0.552 (+0.154 to +1.205) | -0.061 (-0.500 to +0.571) | +0.721 (+0.102 to +1.195) |
| Repeat | kfixed | +0.342 (-0.214 to +0.952) | +0.405 (-0.205 to +0.981) | +0.481 (-0.182 to +0.945) |
| Repeat | kplus | +0.344 (-0.107 to +1.064) | +0.449 (-0.093 to +1.202) | +0.526 (-0.142 to +0.829) |

B repeats the [original comparison](protocol.md). In A neither
build switches indexes. Any difference there has another cause.

For the last column I subtracted A from B in each cluster before
taking medians. That can give a different answer from subtracting
the two columns. I used the same 2,500 draws of order pairs.
The extra checks are exploratory.

[First blocks](tables/blocks.csv) · [Repeat blocks](repeat/tables/blocks.csv)
· [Calculation](control.py)
