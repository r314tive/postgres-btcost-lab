/* Diagnostic addition to nodeIndexscan.c. One fixture per session.
 * The client opts in after preparing both statements. Never use this
 * to make decisions on arbitrary keys or on changing data. */
#include "utils/guc.h"

static bool price_active;
static bool price_set[2];
static bool price_v[2];
static int64 price_count[2][2];
static int64 price_open[2][2];

static void
price_select(LabDispatch *s)
{
	ParamListInfo params;
	ParamExternData *pa;
	bool		explain = s->css.ss.ps.instrument != NULL;
	bool		replay;
	int			i;

	if (!price_active)
	{
		const char *v = explain ? GetConfigOption("btcost.price", true, false) : NULL;

		if (!v || strcmp(v, "on") != 0)
		{
			lab_select(s);
			return;
		}
		price_active = true;
	}

	params = s->css.ss.ps.state->es_param_list_info;
	if (!params || params->numParams != 2 || params->paramFetch || !application_name)
		elog(ERROR, "expected the two-key price fixture");
	pa = params->params;
	if (pa[0].isnull || pa[1].isnull || pa[0].ptype != TEXTOID || pa[1].ptype != INT4OID)
		elog(ERROR, "unexpected price inputs");
	i = DatumGetInt32(pa[1].value);
	if (i != 7 && i != 8)
		elog(ERROR, "unexpected price key");
	i -= 7;
	replay = strcmp(application_name, "btmemory") == 0;
	if (!replay && strcmp(application_name, "btprobe") != 0)
		elog(ERROR, "unexpected price arm");

	if (replay)
	{
		if (!price_set[i])
			elog(ERROR, "missing recorded path");
		s->chosen = lab_open(s, price_v[i]);
		s->vtids = -1;
		s->confidence = -1;
		s->why = "recorded path";
	}
	else
		lab_select(s);

	if (!price_set[i])
	{
		if (!explain)
			elog(ERROR, "expected EXPLAIN before timing");
		price_v[i] = s->chosen == s->v;
		price_set[i] = true;
	}
	if (s->chosen == NULL || (s->chosen == s->v) != price_v[i])
		elog(ERROR, "path differs from the recorded choice");
	if (!explain)
	{
		price_count[replay][i]++;
		price_open[replay][i] += (s->v != NULL);
	}
}

static void
price_explain(ExplainState *es)
{
	if (!price_active)
		return;
	ExplainPropertyInteger("Choose 7", NULL, price_count[0][0], es);
	ExplainPropertyInteger("Choose 8", NULL, price_count[0][1], es);
	ExplainPropertyInteger("Replay 7", NULL, price_count[1][0], es);
	ExplainPropertyInteger("Replay 8", NULL, price_count[1][1], es);
	ExplainPropertyInteger("Choose opens V 7", NULL, price_open[0][0], es);
	ExplainPropertyInteger("Choose opens V 8", NULL, price_open[0][1], es);
	ExplainPropertyInteger("Replay opens V 7", NULL, price_open[1][0], es);
	ExplainPropertyInteger("Replay opens V 8", NULL, price_open[1][1], es);
}
