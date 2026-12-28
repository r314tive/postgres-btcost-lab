"""One bounded negative observation in a backend. Never forces the alternate."""
from pathlib import Path
src=Path(__file__).parent
ex=(src/'guardexec.c').read_text()
ex=ex.replace('    int         vtids;', '''    Oid         candidate_oid;
    int32       candidate_ver;
    IndexScanInstrumentation counter;
    int         vtids;''')
assert 'Oid         candidate_oid' in ex
memo='''/* Lab only. No relation, snapshot or executor pointers persist across queries.
 * Each veto is limited to 31 more qualified encounters with the same key.
 * Inaccurate feedback can only cause a return to the original plan. */
static struct {
    Oid oid;
    int32 ver;
    int remaining;
} k_negative;

static void
k_backoff(LabDispatch *s)
{
    if (OidIsValid(s->candidate_oid))
    {
        k_negative.oid = s->candidate_oid;
        k_negative.ver = s->candidate_ver;
        k_negative.remaining = 31;
    }
}

'''
ex=ex.replace('static void\nlab_select',memo+'static void\nlab_select')
a=ex.index('	/* A frequent value')
b=ex.index('	s->vtids = k_first',a)
ex=ex[:a]+'''	{
		CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
		ParamListInfo params = estate->es_param_list_info;

		if (params && params->numParams >= 2 && !params->paramFetch)
		{
			ParamExternData *arg = &params->params[1];

			if (!arg->isnull && arg->ptype == INT4OID)
			{
				s->candidate_ver = DatumGetInt32(arg->value);
				s->candidate_oid = lsecond_node(IndexScan, cp->custom_plans)->indexid;
				if (cp->custom_private && list_member_int(cp->custom_private, s->candidate_ver))
				{
					s->veto = true;
					s->why = "abstain on frequent value";
					return;
				}
				if (k_negative.remaining > 0 && k_negative.oid == s->candidate_oid &&
					k_negative.ver == s->candidate_ver)
				{
					k_negative.remaining--;
					s->why = "recent negative evidence";
					return;
				}
			}
		}
	}
	/* Count primitive searches in the normal path as well as EXPLAIN. */
	lab_open(s, true);
	if (s->v->iss_Instrument == NULL)
		s->v->iss_Instrument = &s->counter;
''' + ex[b:]
ex=ex.replace('s->vtids = k_first(lab_open(s, true), estate, s, false);','s->vtids = k_first(s->v, estate, s, false);')
ex=ex.replace('s->why = use_v ? "confident V" : "abstain after V";','''s->why = use_v ? "confident V" : "abstain after V";
		if (!use_v && s->vtids > 128)
			k_backoff(s);''')
ex=ex.replace('return ExecProcNode((PlanState *) s->chosen);','''{
		TupleTableSlot *slot = ExecProcNode((PlanState *) s->chosen);

		if (TupIsNull(slot) && s->chosen == s->v &&
			s->v->iss_Instrument->nsearches > 4)
			k_backoff(s);
		return slot;
	}''')
(src/'memoryexec.c').write_bytes(ex.encode())
build=(src/'guard.sh').read_text().replace('kguard','kmemory').replace('guardexec.c','memoryexec.c')
(src/'memory.sh').write_bytes(build.encode())
