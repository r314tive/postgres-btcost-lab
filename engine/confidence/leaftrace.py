"""Diagnostic-only record of the pages visited and predicate checks inside nbtree."""
from bounded import change,head,bt,search,ex
readpage='src/backend/access/nbtree/nbtreadpage.c'
def instrument(files,limit):
    files[head]=change(files[head],'} BTScanOpaqueData;', '''	int			lab_firsts;
	int			lab_hops;
	int			lab_checks;
	int			lab_nread;
	BlockNumber lab_pages[192];
} BTScanOpaqueData;''')
    s=change(files[bt],'so = palloc_object(BTScanOpaqueData);','so = palloc0_object(BTScanOpaqueData);')
    s=change(s,'\t\t\tbatch = _bt_first(scan, dir);\n\t\t}', '\t\t\tso->lab_firsts++;\n\t\t\tbatch = _bt_first(scan, dir);\n\t\t}')
    files[bt]=s
    files[search]=change(files[search],'/* read blkno, but check for interrupts first */','((BTScanOpaque) scan->opaque)->lab_hops++;\n\t\t\t/* read blkno, but check for interrupts first */')
    s=change(files[readpage],'\tbtnewbatch->prevPage = opaque->btpo_prev;', '''	if (so->lab_nread < lengthof(so->lab_pages))
		so->lab_pages[so->lab_nread] = btnewbatch->batchPage;
	so->lab_nread++;
	btnewbatch->prevPage = opaque->btpo_prev;''')
    s=change(s,'\t\t\tpasses_quals = _bt_checkkeys(scan, &pstate, arrayKeys,','\t\t\tso->lab_checks++;\n\t\t\tpasses_quals = _bt_checkkeys(scan, &pstate, arrayKeys,',2)
    s=change(s,'\t\t\t_bt_checkkeys(scan, &pstate, arrayKeys, itup, truncatt);','\t\t\tso->lab_checks++;\n\t\t\t_bt_checkkeys(scan, &pstate, arrayKeys, itup, truncatt);')
    files[readpage]=s
    s=files[ex]
    if not limit:s=change(s,'((BTScanOpaque) scan->opaque)->lab_steps = 5;','((BTScanOpaque) scan->opaque)->lab_steps = 0; /* unbounded diagnostic */')
    s=change(s,'} LabDispatch;', '''	int			d_firsts;
	int			d_hops;
	int			d_checks;
	int			d_nread;
	char	   *d_pages;
} LabDispatch;''')
    s=change(s,'\t\tif (so->lab_steps < 0)', '''		if (trace)
		{
			StringInfoData seq;

			initStringInfo(&seq);
			s->d_firsts = so->lab_firsts;
			s->d_hops = so->lab_hops;
			s->d_checks = so->lab_checks;
			s->d_nread = so->lab_nread;
			for (int j = 0; j < so->lab_nread && j < lengthof(so->lab_pages); j++)
				appendStringInfo(&seq, "%s%u", j ? "," : "", so->lab_pages[j]);
			s->d_pages = seq.data;
		}
		if (so->lab_steps < 0)''')
    files[ex]=change(s,'\tExplainPropertyText("Native route", "U", es);','''	ExplainPropertyText("Native route", "U", es);
	ExplainPropertyInteger("V primitive starts", NULL, s->d_firsts, es);
	ExplainPropertyInteger("V lateral moves", NULL, s->d_hops, es);
	ExplainPropertyInteger("V key tests", NULL, s->d_checks, es);
	ExplainPropertyInteger("V leaf visits", NULL, s->d_nread, es);
	ExplainPropertyText("V leaf sequence", s->d_pages ? s->d_pages : "", es);''')
