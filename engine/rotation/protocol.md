# Give every statement the first block

I got a difference of −0.268 µs per completed call between two
identical uses of the same prepared statement in the [cost test](../price/README.md).
I had balanced the order within each mix. I had also rotated the
mixes. On Packed, B sometimes ran in the very first block and D
never did. [Count the positions](../price/order.py).

## Rotate the labels

Keep four readers on six shared guest CPUs. For each cluster run
four groups of four readers. Give each group fresh connections,
the same preparation and the same sequence of 64 blocks as in the
cost test. At a given block keep the mix, the key sequence on each
reader and the release order fixed. Rotate only the statement labels.

| Rotation | Where A was | Where B was | Where C was | Where D was |
| ---: | --- | --- | --- | --- |
| 0 | A | B | C | D |
| 1 | B | C | D | A |
| 2 | C | D | A | B |
| 3 | D | A | B | C |

Each arm gets each position once in the same cluster. Shuffle the
order of the four groups. Use that order on every build for a given
history and epoch. Check the positions in the records.

## Compare

Use the [same four arms](../price/protocol.md#take-four-readings)
and T = (B + D) / 2. First average the four rotations inside each
cluster. Keep rotation 0 separately. It has the old order at four
readers. Count the choices for every key on the diagnostic build.

- Check B minus D on kfixed for Packed. I expect the absolute value
  of the mean to be smaller over all four rotations than on rotation 0.
  Also check T minus C. These three arms all make the same decision.
- For Packed, compare T minus C on the diagnostic build with the same
  difference on kfixed. This is the extra cost over replay, adjusted
  for the control. I expect it to be positive. Report both estimates.
- Measure the saving A minus T on kfixed. I expect it to be larger on
  Packed than Even. Use the same [epoch intervals](../scaling/reading.md)
  on the matched differences. Keep the two mixes separate.
- Run the same schedules on kpool and unmodified PostgreSQL. Compare
  T across builds to include the clock on the original server as well.
  Compare kpool and kfixed to hold the allocator fixed. Keep the
  [original width test](../scaling/protocol.md) separate.

Use the same twelve histories. Check s24 and s43 on all four builds
first. Exclude these eight clusters. Use six new shuffled schedules
and their reverses. Keep all blocks. Stop on a wrong result, a path
mismatch on replay, a bad counter, a missing position or an incomplete
schedule. This gives 576 timed clusters and 141,557,760 calls.

[Schedule](rotation.py) · [Frozen inputs](inputs.json) · [Reproduction](replay.md)
