# How close was the prediction?

I made [a prediction](prediction.md) from the time for one reader
on each key. I kept it fixed for the next three runs. With four
readers it was closer than zero on ten of the twelve histories.
At eight readers it did worse than zero on average.

The first two columns give the predicted and observed change in
saving when I packed the calls on key 7. The last two give the mean
absolute error over histories, in µs per completed call.

| Readers | Predicted | Observed | Model error | Error at zero |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.000 | +0.119 | 0.442 | 0.442 |
| 2 | +0.340 | +0.374 | 0.367 | 0.593 |
| 3 | +0.459 | +0.357 | 0.210 | 0.644 |
| 4 | +0.518 | +0.386 | 0.430 | 0.689 |
| 6 | +0.345 | −0.352 | 1.557 | 1.886 |
| 8 | +0.259 | −0.202 | 0.997 | 0.804 |
| 12 | +0.173 | +0.116 | 0.699 | 0.794 |
| 4, paired | +0.518 | +0.834 | 0.384 | 0.893 |

On `long` the prediction for four readers was +2.78 µs and I got
+3.22. On `middle` I expected +0.72 and got −0.24. At six readers
the prediction missed the sign of the mean and still gave a smaller
absolute error than zero across histories.

The inputs come from w1 to w3. Only w4 to w6 and Paired in p4 to p6
enter this comparison. I used the same prediction at four readers
with and without CPU assignment. I used this calculation only to predict
the outcome of the experiment. It adds no work to the index choice.
Its 24 blocks per key, history and build took 103.08 s for 1,105,920
calls, excluding setup. These calls were already in w1 to w3.

[Predictions](prediction.csv) · [Observations](tables/observed.csv) · [Errors](tables/accuracy.csv) · [Calculation](score.py)
