"""A bounded decision using index TIDs and transitions between heap blocks.
Prices are approximate. The visible-row budget of the alternate increases with
the lower estimate of the work in a dense range of the first index."""
import hashlib
if __package__:from . import tail_keep as p
else:import tail_keep as p
def source():
    code=p.source().replace('TupleTableSlot *saved[16];','TupleTableSlot *saved[256];\n    int runs,limit,target;')
    code=code.replace('int arm, int cap)\n{','int arm, int cap, ChoiceState *c)\n{\n    BlockNumber last=InvalidBlockNumber;')
    code=code.replace('        seen++;\n    }\n    index_endscan(scan);',r'''        seen++;
        if (c)
        {
            BlockNumber block=ItemPointerGetBlockNumber(&batch->items[pos->item].tableTid);
            c->runs+=(last!=block);
            last=block;
            if (4*seen+14*c->runs>=c->target) break;
        }
    }
    index_endscan(scan);''')
    code=code.replace('if (++seen==17)','if (++seen==c->limit)').replace('c->complete=seen<17;','c->complete=seen<c->limit;')
    code=code.replace('    c->first_seen=prefix_tids(plan,estate,p,first,c->cap);',r'''    c->limit=17;
    if (mode>=32 && first==1)
    {
        c->target=1200+Min(D,10000)*(BLCKSZ==8192 ? 70 : 170);
        c->cap=8192;
        c->first_seen=prefix_tids(plan,estate,p,first,c->cap,c);
        if (4*c->first_seen+14*c->runs>=c->target)
        {
            c->cap=c->first_seen;
            if (mode==32)
                c->limit=Min(257,Max(17,1+c->first_seen/5));
        }
        else
            c->cap=8193; /* sentinel: threshold was not reached */
    }
    else c->first_seen=prefix_tids(plan,estate,p,first,c->cap,NULL);''')
    code=code.replace('mode==31 ? read_small','mode>=31 ? read_small').replace('other,17);','other,17,NULL);')
    code=code.replace('if (c->second_seen<17)','if (c->second_seen<c->limit)')
    code=code.replace('    ExplainPropertyInteger("Before",',r'''    ExplainPropertyInteger("Runs",NULL,c->runs,es);
    ExplainPropertyInteger("Target",NULL,c->target,es);
    ExplainPropertyInteger("Limit",NULL,c->limit,es);
    ExplainPropertyInteger("Before",''')
    assert all(v in code for v in ['c->runs+=','c->cap=8193','int cap, ChoiceState *c)','mode>=31 ? read_small','0,0,31,PGC_SUSET'])
    return code.replace('0,0,31,PGC_SUSET','0,0,33,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
