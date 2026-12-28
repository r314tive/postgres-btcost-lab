# Existing-counter challenger, outside the primary validation

In a diagnostic replay of the t002844 prior scan, pg_stat_get_xact_idx_blocks_fetched on acct_u returned 4 before vs 3 after. Scans, returned TIDs and fetched tuples were 1, 1200, 1 in both. The proxy uses only existing pending index counters at planning. It checks for a block count of tree height plus three, one scan, one fetched tuple, and one more returned TID than the relation's estimated non-HOT updates. It keeps the same target path restrictions as guard.

Predict that the observed +1 can also come from a second leaf with no hint write. Preserve the six development cells and test both transaction orders with 1349, 1537, 1823 and 2027 updates on the original t002844 table. Log the counters at the boundary before PREPARE in every build. Treat one expensive mistaken switch as disqualifying. This is a targeted falsification outside the 16 fresh histories and includes a diagnostic SQL observation.
