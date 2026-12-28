/* Rebuild just the missing base-relation path, including any dominated path
 * which add_path() discarded. The normal matcher owns the index quals. */
extern IndexPath *lab_plain_path(PlannerInfo *root, RelOptInfo *rel, IndexOptInfo *ix);

IndexPath *
lab_plain_path(PlannerInfo *root, RelOptInfo *rel, IndexOptInfo *ix)
{
	IndexClauseSet cs;
	bool		skip = false;
	List	   *paths;
	ListCell   *lc;
	RelOptInfo local = *rel;

	MemSet(&cs, 0, sizeof(cs));
	match_restriction_clauses_to_index(root, ix, &cs);
	local.consider_parallel = false;
	paths = build_index_paths(root, &local, ix, &cs, false, ST_INDEXSCAN, &skip);
	foreach(lc, paths)
	{
		IndexPath  *p = lfirst_node(IndexPath, lc);

		if (p->path.pathtype == T_IndexScan && p->path.parent == rel &&
			p->path.param_info == NULL && p->indexorderbys == NIL &&
			list_length(p->indexclauses) == 1 &&
			!linitial_node(IndexClause, p->indexclauses)->lossy &&
			!ScanDirectionIsBackward(p->indexscandir))
			return p;
	}
	return NULL;
}
