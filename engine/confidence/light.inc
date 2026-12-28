/*
	 * Experimental top-level point scan only. lab_dispatch_plan supplies
	 * two IndexScans over the same heap, with the same target list. All
	 * quals, expression contexts and projections belong to those children.
	 * The parent forwards slots and has no scan expressions of its own.
	 */
	{
		extern const CustomScanMethods lab_dispatch_methods;

		if (cscan->methods == &lab_dispatch_methods &&
			cscan->scan.plan.qual == NIL && cscan->custom_exprs == NIL &&
			cscan->custom_scan_tlist == NIL && list_length(cscan->custom_plans) == 2)
		{
			IndexScanState *u;
			PlanState *child;

			css->methods->BeginCustomScan(css, estate, eflags);
			u = linitial_node(IndexScanState, css->custom_ps);
			child = (PlanState *) u;
			css->ss.ss_currentRelation = u->ss.ss_currentRelation;
			/* Top-level resnames can differ from the children's labels. */
			ExecInitResultTypeTL(&css->ss.ps);
			css->ss.ps.resultops = ExecGetResultSlotOps(child, &css->ss.ps.resultopsfixed);
			css->ss.ps.resultopsset = true;
			return css;
		}
	}
