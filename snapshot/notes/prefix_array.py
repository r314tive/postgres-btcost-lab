"""Literal scalar or a constant one-element text array. Parameter arrays,
NULLs and arbitrary expressions stay on the original code path."""
if __package__:from . import prefix_index as ix
else:import prefix_index as ix
p=ix.p
NAMES=['btmissonly','btmiss']
SHAPE=r'''    if (IsA(ri->clause, OpExpr))
    {
        OpExpr     *op = (OpExpr *) ri->clause;

        args = op->args;
        opno = op->opno;
        coll = op->inputcollid;
    }
    else if (IsA(ri->clause, ScalarArrayOpExpr))
    {
        ScalarArrayOpExpr *op = (ScalarArrayOpExpr *) ri->clause;

        if (!op->useOr)
            return result;
        args = op->args;
        opno = op->opno;
        coll = op->inputcollid;
        array = true;
    }
    else
        return result;
    if (list_length(args) != 2 || !IsA(linitial(args), Var) ||
        !IsA(lsecond(args), Const))
        return result;
    var = linitial_node(Var, args);
    param = lsecond_node(Const, args);
    if (param->constisnull || var->vartype != TEXTOID || var->varattno <= 0 ||
        var->varattno != index->indexkeys[ic->indexcol] ||
        var->varno != index->rel->relid || var->varcollid != coll ||
        get_opcode(opno) != F_TEXTEQ ||
        get_op_opfamily_strategy(opno, index->opfamily[ic->indexcol]) !=
        BTEqualStrategyNumber)
        return result;
    if (array)
    {
        ArrayType  *a;
        bool        one;

        if (param->consttype != TEXTARRAYOID)
            return result;
        a = DatumGetArrayTypeP(param->constvalue);
        one = ARR_NDIM(a) == 1 && ARR_DIMS(a)[0] == 1 && !ARR_HASNULL(a);
        if ((Pointer) a != DatumGetPointer(param->constvalue))
            pfree(a);
        if (!one)
            return result;
    }
    else if (param->consttype != TEXTOID)
        return result;

'''
def patch(raw,old,v):
    prior=ix.patch(raw,old,ix.NAMES[1+NAMES.index(v)])
    code=p.gen.apply(raw,prior.decode())
    pos=code.index('btcost_growing_group(PlannerInfo')
    i=code.index('\tOpExpr',pos);j=code.index('\tVar',i)
    code=code[:i]+p.fmt('''    List       *args;
    Oid         opno;
    Oid         coll;
    bool        array = false;
''')+code[j:]
    i=code.index('\tif (!IsA(ri->clause, OpExpr))',pos)
    j=code.index('\t/* A later CREATE INDEX',i)
    end=code.index('void\nbtcostestimate(PlannerInfo',j)
    code=code[:i]+p.fmt(SHAPE)+code[j:end].replace('op->opno','opno').replace('op->inputcollid','coll')+code[end:]
    return p.gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')
