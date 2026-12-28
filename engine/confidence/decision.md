# What would I pay to tell two index states apart?

In kpair I found two histories with the same first batches but different
winners. [witness.py](witness.py) checks 48 traces and lists the matching
fields in [witness.json](tables/witness.json). They include the two batch
sizes, U's endpoint distance and initial buffer cost, plan estimates,
table and snapshot fields. The parameters are identical.

Call these observations X. They omit the following leaves of V.
A rule that sees only X must give the same answer twice. It cannot pick
both winners. Another observation may distinguish them.

## How expensive is a mistake?

I compared unmodified PostgreSQL, U, with klease, L, over a sequence of
repeated calls. L includes its own reuse policy.

| History | U, µs | L, µs | Check for another batch, µs |
| --- | ---: | ---: | ---: |
| Single | 28.809 | 10.186 | 10.317 |
| Multiple | 28.724 | 77.808 | 29.118 |

Against the cheaper of U and L, U loses a = 18.624 µs in single and L
loses b = 49.084 µs in multiple. With share p for multiple, the expected
losses are `(1 − p)a` and `pb`. The tie is at `a/(a+b)`, about 27.51%.
I use the unrounded observations in [value.py](value.py).

Without a distribution the best fixed choice risks 18.624 µs. Choosing
L with probability t gives losses `(1 − t)a` and `tb`. Their maximum
is smallest where they meet.

```text
t* = a / (a + b)
R* = ab / (a + b) = 13.501 µs
```

I randomize once per sequence. Interleaving calls could change the
cache and reuse history.

Checking for another batch adds an observation and changes what the
executor can do. On this pair its worst observed excess over the better
of U and L was 0.394 µs. At equal weights it saved 9.049 µs over the
best fixed choice. The first read took 26 buffer accesses in both cases,
up from 19. The time and buffer results point in different directions.

## Before and after the probe

Let C₀ be the full cost of the original choice, Z the new observation
and Cₐ the remaining cost of action a after it. D includes opening and
starting the alternative and all work omitted from Cₐ. Count a batch
reused by the executor only once.

```text
G(X) = E[C₀ | X] − E[D + minₐ E[Cₐ | X,Z] | X]
```

Before probing, look for a positive G. After paying D, compare remaining
costs. Resuming U keeps the old batch. It cannot recover D. With repeat
calls, hint lifetime, snapshot changes and frequency also matter.

A Wilson score counts successes on the training grid. It ignores the
size of a loss and the price of getting Z. A long scan without matches
can change the result at the same score. I measured elapsed time with
the actual rule. The minimum in the formula is a reference.

Run `python3 -B verify.py checked` here to regenerate
[value.json](tables/value.json) and [witness.json](tables/witness.json)
and check the pairs and candidate counts. I picked these histories
after finding a failure. The loss bounds hold for their measured costs.

## Same overall share, different tables

For m equally busy histories let each local share of key 7 be
`wᵢ ∈ {0, 10, 50, 100}`. Fix their sum at mp, with p in percent.
For a given assignment let xᵢ and yᵢ be positive measured medians for
the reference and alternative. I want the extremes of

```text
100 (1 − Σ yᵢ / Σ xᵢ).
```

For a trial ratio `a/b` with positive b, optimize the sum of
`a xᵢ − b yᵢ`. For each prefix length and share sum keep only the best
score and assignment. Prefixes with the same sum have the same possible
continuations. Maximizing gives a candidate for the smallest time ratio,
minimizing for the largest. Use the resulting ratio as the next trial.
After the first iteration, a nonzero optimum strictly improves the ratio
on a finite set. Zero certifies the bound. I save both assignments.

[bounds.py](bounds.py) works in units of 1/800,000 µs to reproduce
five printed decimals, the mean of four blocks and the midpoint of two
means. Timer precision is coarser. I compare with enumeration on small
grids. A separate count gives 10,213 assignments for ten histories at
50%. Twelve histories allow 16,777,216 before fixing the share.

The columns worst_us and best_us give absolute differences at the
percentage extremes. Absolute time can have its own extrema elsewhere.

## Change the frequency of the histories

This time I fix the local share in each history and vary the weight qᵢ
of each history. Let sᵢ be its measured saving in µs per call.

```text
g(q) = Σ qᵢ sᵢ
D(q) = ½ Σ |qᵢ − 1/n|
```

Find the least D that makes g zero. If all savings have the same strict
sign, the tie is unreachable. An initial tie needs no movement.

Orient the savings so their mean is positive. Move weight to the smallest
saving, taking it from the largest remaining sources first. Substituting
a larger available donor for a smaller one can only increase the reduction
at the same distance. The last donor may contribute a fraction.
[weights.py](weights.py) uses rational arithmetic and checks the witness
against enumeration on small grids.

In -weights.csv the one_out_low_us and one_out_high_us columns give the
range after dropping any one case. The mass_pct column is D in percent.
Tie weights follow the cases column. Blank means unreachable. Separate
compares binaries. Paired uses the within-build median difference.
The kplus_off arm retains kplus storage. The interaction in
kperf-effects.csv subtracts the saving without reuse from the saving
with reuse.

## Choose one build for the workload

For kperf I keep the same share constraints and choose one of four
builds before serving any calls. Let Tᵦ(w) be its mean client time at
assignment w. Set Iᵦ to one for kcache and kplus, zero otherwise.
C seconds of training over N million calls cost λ = C/N µs per call.
Charge each eligible build once, including the reference.

```text
Rᵦ(λ) = max_w [ Tᵦ(w) + Iᵦ λ − min_a ( Tₐ(w) + Iₐ λ ) ]
       = max_a [ Dᵦₐ + (Iᵦ − Iₐ) λ ]
Dᵦₐ   = max_w [ Tᵦ(w) − Tₐ(w) ]
```

The two finite maxima commute. Comparing with itself ensures nonnegative
regret. I use the share-sum calculation for each ordered pair with
objective Tᵦ − Tₐ and check the worst assignment against all four builds.
The largest loss to PostgreSQL can be negative.

I minimize R over the four builds. The 16 lines have rational intercepts
and slopes −1, 0 or 1. Their order stays fixed between intersections.
I check each nonnegative intersection and one point between neighbours.
In deployment-bands.csv, selected applies to the open interval.
The ties_at_lower_penalty column includes exact ties at the upper end
of the corresponding volume interval. Sunk means training is already
paid. Tests check enumeration and an exact tie.

The winner can still lose to PostgreSQL on some assignments. This
calculation uses fixed medians and the four measured choices. It
does not price ongoing maintenance or retained memory, interpolate
new shares or estimate the chance of a workload on other hardware.
