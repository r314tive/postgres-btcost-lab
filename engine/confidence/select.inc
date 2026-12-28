/* Observe the engine's first batch. Keep the chosen scan positioned so
 * that IndexNext consumes this batch, including any posting-list entries. */
static int
k_first(IndexScanState *node, EState *estate, LabDispatch *s, bool inspect)
{
	IndexScanDesc scan;
	BatchRingItemPos *pos;
	IndexScanBatch b;

	if (node->iss_NumRuntimeKeys && !node->iss_RuntimeKeysReady)
		ExecReScan((PlanState *) node);
	scan = index_beginscan(node->ss.ss_currentRelation, node->iss_RelationDesc,
						   false, estate->es_snapshot, node->iss_Instrument,
						   node->iss_NumScanKeys, 0,
						   ScanRelIsReadOnly(&node->ss) ? SO_HINT_REL_READ_ONLY : SO_NONE);
	node->iss_ScanDesc = scan;
	index_rescan(scan, node->iss_ScanKeys, node->iss_NumScanKeys, NULL, 0);
	if (!scan->usebatchring)
		return -1;
	pos = &scan->batchringbuf.scanPos;
	b = tableam_index_fetch_next_batch(scan, ForwardScanDirection, NULL, pos);
	if (!b)
		return 0;
	tableam_index_scanpos_nextbatch(scan, ForwardScanDirection, b);
	pos->item = b->firstItem - 1;
	if (inspect)
	{
		BlockNumber lo = ItemPointerGetBlockNumber(&b->items[b->firstItem].tableTid);
		BlockNumber hi = ItemPointerGetBlockNumber(&b->items[b->lastItem].tableTid);

		s->span = hi >= lo ? (int64) hi - lo : (int64) lo - hi;
	}
	return b->lastItem - b->firstItem + 1;
}

static void
lab_select(LabDispatch *s)
{
	EState *estate = s->css.ss.ps.state;
	bool trace = s->css.ss.ps.instrument != NULL;
	int64 start = trace ? lab_buffers() : 0;
	bool use_v = false;

	s->chosen = s->u;
	s->confidence = -1;
	s->vtids = -1;
	s->why = "native";
	if (K_MODE == 4 || !ScanDirectionIsForward(estate->es_direction) ||
		estate->es_epq_active || estate->es_snapshot->snapshot_type != SNAPSHOT_MVCC)
		return;
	s->tids = k_first(s->u, estate, s, trace);
	s->probe_b = trace ? lab_buffers() - start : 0;
	if (s->tids <= 1)
	{
		s->why = "small or unavailable U";
		s->empty = s->tids == 0;
		return;
	}
#if K_MODE == 2
	{
		CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
		ParamListInfo params = estate->es_param_list_info;

		use_v = true;
		if (cp->custom_private && params && params->numParams >= 2 && !params->paramFetch)
		{
			ParamExternData *arg = &params->params[1];

			if (!arg->isnull && arg->ptype == INT4OID &&
				list_member_int(cp->custom_private, DatumGetInt32(arg->value)))
			{
				use_v = false;
				s->veto = true;
			}
		}
		s->why = use_v ? "MCV permits V" : "MCV veto";
	}
#else
#if K_MODE == 3
	if (!k_worth_probe(s->tids))
	{
		s->why = "abstain before V";
		return;
	}
#endif
	s->vtids = k_first(lab_open(s, true), estate, s, false);
	if (s->vtids > 0)
	{
#if K_MODE == 3
		s->confidence = k_score(s->tids, s->vtids);
		use_v = s->confidence >= K_THRESHOLD;
		s->why = use_v ? "confident V" : "abstain after V";
#else
		use_v = true;
		s->why = "training V";
#endif
	}
	else
		s->why = "empty or unavailable V";
#endif
	if (use_v)
	{
		index_endscan(s->u->iss_ScanDesc);
		s->u->iss_ScanDesc = NULL;
		s->chosen = lab_open(s, true);
	}
	else if (s->v && s->v->iss_ScanDesc)
	{
		index_endscan(s->v->iss_ScanDesc);
		s->v->iss_ScanDesc = NULL;
	}
	s->setup_b = trace ? lab_buffers() - start - s->probe_b : 0;
}
