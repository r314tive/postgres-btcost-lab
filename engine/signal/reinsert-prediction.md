# A second key whose history is invisible to the update counter

Keep the paired alias experiment, replacing each of the 1199 indexed updates to 7 by one deletion and one insertion of the same key with the new version. Keep the 1199 updates on 9. Both histories use one prepared transaction pin. The final rows must be identical to those in the update-only experiment.

Prediction before this intervention: the update count falls from 2398 to 1199. Guard may now accept a mark on 9 as full coverage even when planning a lookup on 7. A first loss disqualifies this rule as a general solution. Use both prior orders and two mirrored rounds. This targeted test is separate from the frozen validation.
