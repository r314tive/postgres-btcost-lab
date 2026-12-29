# Which two readers finish last?

I added this check while the first [placement run](protocol.md)
was in progress, before looking at its timings. It uses existing
blocks on unmodified PostgreSQL.

In Half, A and B have their own backends on the same CPUs. C and D
have each other's backends. On the even mix all four clients make
240 calls, 60 of them on key 7.

I expect C or D to finish last more than half the time. For each
reader divide the time inside its loop by 240. Compare the mean for
C and D with that for A and B in the same block. Repeat in Together
and Across, where the two sides have the same kind of connection.
Use the same reader labels throughout. The CPU numbers rotate.

Use statement B and show all six epochs. Split ties for last place
equally. Keep this time per reader separate from the parent time
divided by 960 in the [main comparison](../scaling/README.md).
