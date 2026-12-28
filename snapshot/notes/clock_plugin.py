"""Build a test-only reranker for exactly the lab query, trained on clock_train."""
from pathlib import Path
import hashlib,sys,subprocess as sp
if __package__:
    from . import bitmap_build as b,clock_model as model
else:
    import bitmap_build as b,clock_model as model
ROLES={'small':8,'transfer':9,'plan':10}
def numbers(w):return ', '.join(format(v,'.17g') for v in w)
def source():
    rates=model.rates()
    code=b.source
    helper=r'''
#include <math.h>
#include "nodes/makefuncs.h"
#include "optimizer/optimizer.h"
#include "utils/selfuncs.h"
#include "nodes/tidbitmap.h"

static const double trace_beta[16]={@TRACE@};
static const double model_beta[16]={@PLAN@};

/* Microseconds, per custom scan, in the single-user warm-cache lab. */
static double
price_path(int a, const double *coef, double n, double T, double A, double I,
           double D, double x, double y, double z, double cap)
{
    bool ra = a==1 || a==3 || a==5 || a==6;
    bool ri = a==2 || a==4 || a==5 || a==6;
    bool plain = a<=2;
    bool bm = a>=3 && a<=6;
    bool seq = a==7;
    double ja = ra ? x : 0;
    double ji = ri ? y : 0;
    double u = -T * expm1(-ja/T);
    double v = -T * expm1(-ji/T);
    double pa = u <= cap ? 0 : 1 - cap/(2*u);
    double pb = v <= cap ? 0 : 1 - cap/(2*v);
    double pages, checks, recheck, score=0;

    if (ra && ri)
    {
        double hp = Min(Min(u,v), -T * expm1(-z/T));
        double both = Max(hp, u*v/T);
        double p = a==5 ? pa : pb;
        double q = a==5 ? pb : pa;
        double per = a==5 ? ja/Max(1,u) : ji/Max(1,v);
        pages = hp+(both-hp)*(1-(1-pa)*(1-pb));
        checks = (1-p)*(1-q)*z+both*(p*n/T+(1-p)*q*per);
        recheck = Max(0,checks-z);
    }
    else
    {
        pages = u+v;
        checks = ja+ji+(pa+pb)*Max(0,pages*n/T-ja-ji);
        recheck = Max(0,checks-ja-ji);
    }
    {
        double features[16] = {1,ra+D*ri,ra*(1+x*A/n),ri*(D+y*I/n),
            ja*plain,ji*plain,(u-D*T*expm1(-ji/(D*T)))*plain,ja*bm,ji*bm,
            (u+v)*bm,pages*bm,checks*bm,recheck*bm,T*seq,n*seq,z};
        for (int j=0;j<16;j++)
            score+=features[j]*coef[j];
    }
    return score;
}

static int
choose_path(PlannerInfo *root, RelOptInfo *rel, Index rti, IndexPath **arms, int mode)
{
    double n=Max(1,rel->tuples);
    double T=Max(1,rel->pages);
    double sa=arms[0]->indexselectivity, si=arms[1]->indexselectivity;
    double x=clamp_row_est(n*sa), y=clamp_row_est(n*si);
    double z=clamp_row_est(n*(sa*si));
    double cap=tbm_calculate_entries((Size) work_mem * 1024);
    double D, best=0;
    int winner=0;
    VariableStatData data;
    bool isdefault;

    if (mode==8)
        return x<=y ? 1 : 2;
    examine_variable(root,(Node *)makeVar(rti,2,INT4OID,-1,InvalidOid,0),rti,&data);
    D=Max(1,rint(get_variable_numdistinct(&data,&isdefault)));
    ReleaseVariableStats(data);
    for (int j=1;j<=7;j++)
    {
        double cost=price_path(j,mode==9 ? trace_beta : model_beta,n,T,
                               arms[0]->indexinfo->pages,arms[1]->indexinfo->pages,
                               D,x,y,z,cap);
        if (!winner || cost<best)
        {
            winner=j;
            best=cost;
        }
    }
    return winner;
}
'''.replace('@TRACE@',numbers(rates['trace'])).replace('@PLAN@',numbers(rates['plan']))
    code=code.replace('PG_MODULE_MAGIC;',helper+'\nPG_MODULE_MAGIC;')
    code=code.replace('Path *take;','Path *take;\n    int order=pick;')
    lo=code.index('    if (pick==7)')
    hi=code.index('    rel->partial_pathlist',lo)
    code=code[:lo]+'''    if (pick>=8)
        order=choose_path(root,rel,rti,arms,pick);
'''+code[lo:hi].replace('pick','order')+code[hi:]
    return code.replace('0,0,7,PGC_SUSET','0,0,10,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
