"""Mode 34. Apply both work-dependent budgets to physical TID streams.
The selected built-in Index Scan then executes from scratch, including MVCC and quals."""
import hashlib
if __package__:from . import tail_work as p
else:import tail_work as p
def source():
    code=p.source().replace('if (mode==32)','if (mode==32 || mode==34)')
    old='''        if (mode==30)
            c->chosen=other;'''
    assert old in code
    code=code.replace(old,'''        if (mode==34)
        {
            c->second_seen=prefix_tids(plan,estate,p,other,c->limit,NULL);
            if (c->second_seen<c->limit) c->chosen=other;
        }
        else if (mode==30)
            c->chosen=other;''')
    return code.replace('0,0,33,PGC_SUSET','0,0,34,PGC_SUSET')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
