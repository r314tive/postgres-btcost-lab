"""A second preregistered treatment. Never changes the trained score table."""
from pathlib import Path
src=Path(__file__).parent
plan='#include "access/htup_details.h"\n'+(src/'plan.c').read_text()
a=plan.index('\tother = lab_plain_path')
plan=plan[:a]+'''	/* Training uses a single tenant. Skip scans across many prefixes can
	 * return a tiny, unrepresentative first batch. Abstain at plan time. */
	{
		HeapTuple t = SearchSysCache3(STATRELATTINH,
			ObjectIdGetDatum(planner_rt_fetch(rel->relid,root)->relid),
			Int16GetDatum(1), BoolGetDatum(false));
		bool single;

		if (!HeapTupleIsValid(t))
			return plan;
		single = ((Form_pg_statistic) GETSTRUCT(t))->stadistinct == 1.0;
		ReleaseSysCache(t);
		if (!single)
			return plan;
	}
'''+plan[a:]
plan=plan.replace('if (K_MODE == 2)','if (K_MODE == 5)').replace('slot.numbers[j] >= 0.01','slot.numbers[j] * rel->tuples > 128.0')
(src/'guardplan.c').write_bytes(plan.encode())
ex=(src/'exec.c').read_text().replace('#if K_MODE == 3','#if K_MODE == 3 || K_MODE == 5')
marker='''	s->vtids = k_first(lab_open(s, true), estate, s, false);'''
ex=ex.replace(marker,'''	/* A frequent value can only suppress speculation, never enable it. */
	{
		CustomScan *cp = (CustomScan *) s->css.ss.ps.plan;
		ParamListInfo params = estate->es_param_list_info;

		if (cp->custom_private && params && params->numParams >= 2 && !params->paramFetch)
		{
			ParamExternData *arg = &params->params[1];

			if (!arg->isnull && arg->ptype == INT4OID &&
				list_member_int(cp->custom_private, DatumGetInt32(arg->value)))
			{
				s->veto = true;
				s->why = "abstain on frequent value";
				return;
			}
		}
	}
'''+marker)
(src/'guardexec.c').write_bytes(ex.encode())
build=(src/'build.sh').read_text().replace('kstock) mode=4;;','kguard) mode=5;;')
build=build.replace('if [ "$mode" = 3 ]','if [ "$mode" = 5 ]').replace('$d/plan.c','$d/guardplan.c').replace('$d/exec.c','$d/guardexec.c')
build=build[:build.index('case "$name"')]+'''test "$name" = kguard
mode=5
'''+build[build.index('test ! -e'):]
(src/'guard.sh').write_bytes(build.encode())
