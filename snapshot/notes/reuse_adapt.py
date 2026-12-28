"""Second variant. Charge estimated marginal heap misses and long text checks.
Each plan has affine cost on the interval of miss fractions, so equal winners
at both endpoints imply that cache sampling cannot affect this decision.
"""
from pathlib import Path
import hashlib
if __package__:
    from . import reuse_plugin as p
else:import reuse_plugin as p
POLICY=r'''
static int
adjusted(List *sizes,int x,int y,int width,int mode,double f)
{
    double n=intVal(list_nth(sizes,0)), T=intVal(list_nth(sizes,1));
    double A=intVal(list_nth(sizes,2)), I=intVal(list_nth(sizes,3));
    double D=intVal(list_nth(sizes,4));
    double cap=tbm_calculate_entries((Size) work_mem * 1024);
    double z=clamp_row_est((double)x*y/n);
    double lo=Max(0.,x+y-n);
    double hz=-T*expm1(-z/T), hx=-T*expm1(-x/T), hy=-T*expm1(-y/T);
    double cost_text=(mode==24 ? 0. : .0002*Max(0,width-128)*lo);
    double per=1.2*(BLCKSZ/8192.0);
    int which=0;
    double best=0;
    for (int j=1;j<=7;j++)
    {
        double base=price_path(j,trace_beta,n,T,A,I,D,x,y,z,cap);
        double h=j==7 ? T : (j==1 || j==3) ? hx : (j==2 || j==4) ? hy : hz;
        double cost=base+h*f*per;
        if (j==2 || j==4 || j==7)
            cost+=cost_text;
        if (!which || cost<best) { best=cost; which=j; }
    }
    return which;
}

static int
route(ChoiceState *c, EState *estate, CustomScan *plan, List *data, ParamListInfo p)
{
    int mode=intVal(lfourth(data));
    List *sizes=lthird(data);
    int width=0;
    int a,b;
    c->tested=c->hits=c->unknown=0;
    if (mode<22)
        return winner(sizes,c->x,c->y,mode);
    if (!p->params[0].isnull)
    {
        text *key=DatumGetTextPP(p->params[0].value);
        width=VARSIZE_ANY_EXHDR(key);
    }
    c->width=width;
    a=adjusted(sizes,c->x,c->y,width,mode,0);
    b=adjusted(sizes,c->x,c->y,width,mode,1);
    c->lo=a; c->hi=b;
    if (a==b || mode==23)
        return a;
    else
    {
        IndexScan *idx=linitial_node(IndexScan,plan->custom_plans);
        Relation heap=ExecGetRangeTableRelation(estate,idx->scan.scanrelid,false);
        Sample draws;
        if (RelationUsesLocalBuffers(heap)) return a;
        locations(&draws,intVal(list_nth(sizes,1)),16,(uint64)sample_seed);
        for (int j=0;j<draws.n;j++)
        {
            int state=present(heap,draws.pos[j]);
            c->hits+=(state>0);
            c->unknown+=(state<0);
        }
        c->tested=draws.n;
        if (c->unknown || !draws.n) return a;
        return adjusted(sizes,c->x,c->y,width,mode,1.-(double)c->hits/draws.n);
    }
}
'''
def source():
    code=p.source().replace('    int x,y,chosen;', '    int x,y,chosen,width,lo,hi,tested,hits,unknown;')
    code=code.replace('static Node *\nnew_choice',POLICY+'\nstatic Node *\nnew_choice')
    code=code.replace('    c->chosen=winner(lthird(data),c->x,c->y,intVal(lfourth(data)));',
                      '    c->chosen=route(c,estate,plan,data,p);')
    code=code.replace('    ExplainPropertyInteger("Menu",',r'''    ExplainPropertyInteger("Width Bytes",NULL,c->width,es);
    ExplainPropertyInteger("Low",NULL,c->lo,es);
    ExplainPropertyInteger("High",NULL,c->hi,es);
    ExplainPropertyInteger("Tested",NULL,c->tested,es);
    ExplainPropertyInteger("Resident",NULL,c->hits,es);
    ExplainPropertyInteger("Unknown",NULL,c->unknown,es);
    ExplainPropertyInteger("Menu",''')
    code=code.replace('    if (!pick)\n        return;', '''    if (!pick || rte->tablesample || rte->inh || IS_DUMMY_REL(rel))
        return;''')
    code=code.replace('0,0,21,PGC_SUSET','0,0,24,PGC_SUSET')
    assert all(v in code for v in ['c->chosen=route','0,0,24,PGC_SUSET','\nroute(ChoiceState','rte->tablesample'])
    return code
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
