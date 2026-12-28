"""Reuse the previous eligibility checks. Only wrap a genuine vanilla U plan."""
from pathlib import Path
d = Path(__file__).resolve().parent
src=d.parent/'dispatch'
(d/'paths.c').write_bytes((src/'paths.c').read_bytes())
s=(src/'plan.c').read_text()
a=s.index('\tother = lab_plain_path')
b=s.index('\tif (LAB_MODE < 2)')
c=s.index('    cs = makeNode(CustomScan);')
s=(s[:a]+'''	/* If the built-in planner chose V or a different access method, leave
	 * the whole plan untouched. No synthesized "fallback" path. */
	if (initial->indexid != u->indexoid)
		return plan;
'''+s[a:b]+s[c:]).replace('LAB_MODE == 5','K_MODE == 2')
(d/'plan.c').write_bytes(s.encode())
s=(src/'exec.c').read_text()
s=s[:s.index('/* No heap tuple')].replace('LAB_MODE == 1','false').replace('bool veto;', '''bool        veto;
    int         vtids;
    int         confidence;
    const char *why;''')+(d/'select.inc').read_text()+s[s.index('static TupleTableSlot *\nlab_exec'):]
s=s.replace('ExplainPropertyBool("MCV veto"', '''ExplainPropertyText("Native route", "U", es);
    ExplainPropertyText("Decision", s->why ? s->why : "not executed", es);
    ExplainPropertyInteger("V TIDs", NULL, s->vtids, es);
    ExplainPropertyInteger("Confidence bp", NULL, s->confidence, es);
    ExplainPropertyBool("MCV veto"''')
(d/'exec.c').write_bytes(s.encode())
