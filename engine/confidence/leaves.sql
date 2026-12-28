\echo STEP leaves
SELECT json_agg(json_build_array(s.blkno, s.btpo_prev, s.btpo_next, s.live_items,
       s.dead_items, s.free_size) ORDER BY s.blkno)
FROM generate_series(1, pg_relation_size('acct_ver')/8192 -1) i(n),
     LATERAL bt_page_stats('acct_ver',i.n) s
WHERE s.btpo_level=0 AND s.type IN ('l','r');
