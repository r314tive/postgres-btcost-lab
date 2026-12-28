CREATE EXTENSION IF NOT EXISTS pageinspect;
CREATE EXTENSION IF NOT EXISTS pgstattuple;
CREATE EXTENSION IF NOT EXISTS amcheck;
SELECT bt_index_check('acct_u'::regclass, false, false);
SELECT bt_index_check('acct_ver'::regclass, false, false);
\echo STEP pages
WITH rel(idx) AS (VALUES ('acct_u'), ('acct_ver')),
pages AS MATERIALIZED
(
 SELECT r.idx, b.blkno, b.btpo_next
 FROM rel r, LATERAL generate_series(1, pg_relation_size(r.idx::regclass)/8192-1) i(n),
 LATERAL bt_page_stats(r.idx,i.n) b
 WHERE b.btpo_level=0 AND b.type IN ('l','r')
),
items AS
(
 SELECT p.idx, p.blkno, i.itemoffset, i.dead, i.tids
 FROM pages p, LATERAL bt_page_items(p.idx,p.blkno) i
 WHERE p.btpo_next=0 OR i.itemoffset>1
),
totals AS
(
 SELECT idx,count(DISTINCT blkno) AS leaves, count(*) AS entries,
   count(*) FILTER(WHERE tids IS NOT NULL) AS posting_lists,
   max(coalesce(cardinality(tids),1)) AS largest_posting,
   sum(coalesce(cardinality(tids),1)) AS physical_tids,
   sum(coalesce(cardinality(tids),1)) FILTER(WHERE dead) AS killed_tids,
   count(*) FILTER(WHERE dead) AS dead_entries
 FROM items GROUP BY idx
)
SELECT json_object_agg(t.idx,json_build_object('items',row_to_json(t),
        'leaf_pages',s.leaf_pages,'density',s.avg_leaf_density,
        'height',s.tree_level))
FROM totals t, LATERAL pgstatindex(t.idx::regclass) s;
\echo STEP truth
SELECT json_build_object('v7',count(*) FILTER(WHERE ver=7),
  'prefixes',count(DISTINCT tenant),'rows',count(*),
  'mcv',(SELECT most_common_vals::text FROM pg_stats WHERE tablename='acct' AND attname='ver'),
  'freq',(SELECT most_common_freqs FROM pg_stats WHERE tablename='acct' AND attname='ver')) FROM acct;
